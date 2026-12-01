"""Synthetic row-date contracts; no production state or data."""
import copy
import json
from pathlib import Path
import pytest
from ctxsplice.adapters.chatgpt import ChatGPTSource
from ctxsplice.adapters.openwebui import OpenWebUICandidate
from ctxsplice.models import BridgeError
from ctxsplice.migration.engine import build_plan
from ctxsplice.migration.audit import audit_archive
from test_migration import target, archive, setup, execute


def test_source_dates_and_legacy_identity():
    records=json.loads((Path(__file__).parent/'fixtures/chatgpt-synthetic.json').read_text())
    old,_=ChatGPTSource().parse(records,'0'*64)
    records[0].update(create_time=1600000000.75,update_time=1700000000.99)
    new,_=ChatGPTSource().parse(records,'0'*64)
    c=new.conversations[0]
    assert (c.created_at,c.updated_at)==(1600000000,1700000000)
    assert c.timestamp_provenance['updated_at'].startswith('chatgpt.update_time;')
    assert c.provenance==old.conversations[0].provenance
    assert c.fingerprint()==old.conversations[0].fingerprint()
    assert OpenWebUICandidate().chats(new)[0]['updated_at']==1700000000
    assert 'updated_at' not in OpenWebUICandidate().chats(old)[0]


@pytest.mark.parametrize('value',[True,'123',float('nan'),float('inf'),0,-1,2**63])
def test_invalid_source_dates(value):
    records=json.loads((Path(__file__).parent/'fixtures/chatgpt-synthetic.json').read_text())
    records[0]['update_time']=value
    with pytest.raises(BridgeError):ChatGPTSource().parse(records,'0'*64)


def test_dates_recovery_audit_and_new_activity_conflict(target,archive,tmp_path):
    a=archive.conversations[0];a.created_at=1500000000;a.updated_at=1600000000
    b=copy.deepcopy(a);b.id+='-later';b.updated_at=1700000000
    archive.conversations.append(b)
    client,store,state,plan=setup(target,archive,tmp_path)
    target.lose_import_response=True
    _,state=execute(client,archive,store,state,plan)
    assert len(target.chats)==1
    state=store.load(client.identity,'synthetic-export-sha')
    plan=build_plan(client,archive,state,'synthetic-export-sha')
    assert plan['counts']['imports']==1 and plan['counts']['recoveries']==1
    report,state=execute(client,archive,store,state,plan)
    assert report['status']=='verified'
    ordered=sorted(target.chats.values(),key=lambda c:c['updated_at'],reverse=True)
    assert [c['updated_at'] for c in ordered]==[1700000000,1600000000]
    assert audit_archive(client,archive,state,'synthetic-export-sha')['status']=='passed'
    assert build_plan(client,archive,state,'synthetic-export-sha')['counts']['imports']==0
    target.chats[ordered[0]['id']]['updated_at']=1800000000
    before=copy.deepcopy(target.chats)
    assert not build_plan(client,archive,state,'synthetic-export-sha')['ready']
    assert target.chats==before


def test_old_checkpoint_survives_new_source_dates(target,archive,tmp_path):
    client,store,state,plan=setup(target,archive,tmp_path)
    _,state=execute(client,archive,store,state,plan)
    before=copy.deepcopy(state)
    archive.conversations[0].created_at=1500000000
    archive.conversations[0].updated_at=1600000000
    plan=build_plan(client,archive,state,'synthetic-export-sha')
    assert plan['ready'] and plan['counts']['imports']==0
    assert state==before
    assert audit_archive(client,archive,state,'synthetic-export-sha')['status']=='passed'
    state['conversations'][archive.conversations[0].id]['status']='unknown'
    store.save(state)
    plan=build_plan(client,archive,state,'synthetic-export-sha')
    assert plan['counts']['recoveries']==1
    report,state=execute(client,archive,store,state,plan)
    assert report['status']=='verified'
    assert len(target.chats)==1
    archive.conversations[0].messages[0].text+='changed'
    assert not build_plan(client,archive,state,'synthetic-export-sha')['ready']


def test_dedup_retains_dates_and_rejects_conflicting_metadata(archive):
    from ctxsplice.pipeline import process
    from ctxsplice.privacy import PrivacyPolicy
    other=copy.deepcopy(archive.conversations[0]);other.updated_at=1600000000
    archive.conversations.append(other)
    merged,_=process(archive,PrivacyPolicy(),{})
    assert len(merged.conversations)==1 and merged.conversations[0].updated_at==1600000000
    archive.conversations[0].updated_at=1700000000
    with pytest.raises(BridgeError):process(archive,PrivacyPolicy(),{})
