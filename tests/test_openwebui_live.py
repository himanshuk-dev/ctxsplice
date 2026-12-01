"""Explicitly opted-in synthetic acceptance; never runs against a default host.

Run again with the SAME state file after manually restarting the disposable target
for persistence validation. Leaves the two synthetic folders/chats for inspection;
never deletes or renames destination data.
"""
import copy
import json
import os
from pathlib import Path

import pytest

from ctxsplice.adapters.chatgpt import ChatGPTSource
from ctxsplice.connectors.openwebui import OpenWebUIClient
from ctxsplice.migration.engine import build_plan, execute_plan
from ctxsplice.migration.manifest import ManifestStore
from ctxsplice.models import digest
from ctxsplice.pipeline import process
from ctxsplice.privacy import PrivacyPolicy


@pytest.mark.skipif(os.environ.get('CTXSPLICE_LIVE_DISPOSABLE') != '1',
                    reason='Live writes require explicit disposable-target opt-in')
def test_disposable_two_projects_migrate_verify_rerun_and_persist():
    required = ['CTXSPLICE_LIVE_URL','CTXSPLICE_OPENWEBUI_TOKEN','CTXSPLICE_LIVE_STATE']
    assert all(os.environ.get(k) for k in required), 'Set an explicit disposable URL, credential, and private persistent state file'
    client = OpenWebUIClient(os.environ['CTXSPLICE_LIVE_URL'], os.environ['CTXSPLICE_OPENWEBUI_TOKEN'],
                            allow_http=os.environ.get('CTXSPLICE_LIVE_ALLOW_HTTP') == '1')
    try:
        client.connect()
        store = ManifestStore(os.environ['CTXSPLICE_LIVE_STATE'])
        run_id = digest(str(store.path.resolve()))[:10]
        fixture = json.loads((Path(__file__).parent/'fixtures/chatgpt-synthetic.json').read_text())[0]
        records = []; projects = {}; source = {}
        for i in range(2):
            row = copy.deepcopy(fixture); row['id'] = f'synthetic-live-{i}-{run_id}'
            row['project_id'] = f'synthetic-source-{i}'
            row['mapping']['u']['message']['content']['parts'] = [f'Synthetic acceptance question {i}']
            records.append(row); projects[str(i)] = f'CtxSplice acceptance {run_id} {i}'; source[row['project_id']] = str(i)
        archive, _ = ChatGPTSource().parse(records, digest(records))
        archive, _ = process(archive, PrivacyPolicy(), {'projects':projects, 'source_projects':source})
        state = store.load(client.identity, digest(records))
        for _ in range(2):
            plan = build_plan(client, archive, state, digest(records))
            assert plan['ready'], plan
            report, state = execute_plan(client, archive, plan, state, store, approved_plan_id=plan['plan_id'])
            assert report['status'] == 'verified', report
        assert len(state['folders']) == 2 and len(state['conversations']) == 2
        folders = client.folders()
        assert all(sum(f['name'] == name for f in folders) == 1 for name in projects.values())
        assert all(len(client.find_marker(row['marker'])) == 1 for row in state['conversations'].values())
        assert build_plan(client, archive, state, digest(records))['counts']['imports'] == 0
    finally:
        client.close()


@pytest.mark.skipif(os.environ.get('CTXSPLICE_LIVE_DISPOSABLE') != '1',
                    reason='Live writes require explicit disposable-target opt-in')
def test_disposable_nul_unicode_recovery_and_supported_audit():
    from ctxsplice.migration.audit import audit_archive
    from ctxsplice.models import Archive, Conversation, Message, Project, Provenance
    required=['CTXSPLICE_LIVE_URL','CTXSPLICE_OPENWEBUI_TOKEN','CTXSPLICE_LIVE_STATE']
    assert all(os.environ.get(k) for k in required)
    client=OpenWebUIClient(os.environ['CTXSPLICE_LIVE_URL'],os.environ['CTXSPLICE_OPENWEBUI_TOKEN'],
        allow_http=os.environ.get('CTXSPLICE_LIVE_ALLOW_HTTP')=='1')
    try:
        client.connect();store=ManifestStore(os.environ['CTXSPLICE_LIVE_STATE']);run=digest(str(store.path.resolve()))[:10]
        conversations=[]
        for i in range(2):
            text='Synthetic question\u2028line\u2029next\u0085paragraph'+ ('\x00A\x00B\x00' if i==0 else '')
            conversations.append(Conversation('finalization-'+run+'-'+str(i),'Synthetic finalization '+str(i),
                [Message('u',None,'user',text,100.0),Message('a','u','assistant','First',101.0),
                 Message('b','u','assistant','Alternative',102.0)],'b',source_project_id='source-'+str(i),
                 project_id=str(i),provenance=[Provenance('synthetic','0'*64,i,'synthetic-'+str(i))]))
        archive=Archive(conversations,[Project(str(i),'CtxSplice finalization '+run+' '+str(i)) for i in range(2)])
        sha=digest(archive.to_dict());state=store.load(client.identity,sha)
        plan=build_plan(client,archive,state,sha);assert plan['ready']
        result,state=execute_plan(client,archive,plan,state,store,approved_plan_id=plan['plan_id'])
        assert result['status']=='verified_with_transformations'
        existing={cid:r['destination_chat_id'] for cid,r in state['conversations'].items()}
        cid=conversations[0].id;state['conversations'][cid]['status']='unknown';store.save(state)
        state=store.load(client.identity,sha)
        plan=build_plan(client,archive,state,sha)
        assert plan['counts']['imports']==0 and plan['counts']['recoveries']==1
        result,state=execute_plan(client,archive,plan,state,store,approved_plan_id=plan['plan_id'])
        assert result['status']=='verified_with_transformations'
        before=store.path.read_bytes()
        audit=audit_archive(client,archive,state,sha)
        assert audit['status']=='passed' and audit['summary']['verified']==2
        assert audit['summary']['duplicate_markers']==audit['summary']['missing_markers']==0
        assert audit['summary']['lossy_conversations']==1
        assert store.path.read_bytes()==before
        assert existing=={cid:r['destination_chat_id'] for cid,r in state['conversations'].items()}
        plan=build_plan(client,archive,store.load(client.identity,sha),sha)
        assert plan['counts']['imports']==plan['counts']['create_folders']==0
        fd=os.open(store.path.with_name('acceptance-audit.json'),os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        with os.fdopen(fd,'w') as stream:json.dump(audit,stream,indent=2)
    finally:client.close()


@pytest.mark.skipif(os.environ.get('CTXSPLICE_LIVE_DISPOSABLE') != '1',
                    reason='Live writes require explicit disposable-target opt-in')
def test_disposable_historical_timestamps_recovery_and_ordering():
    from ctxsplice.models import Archive, Conversation, Message, Project
    from ctxsplice.migration.audit import audit_archive
    required=['CTXSPLICE_LIVE_URL','CTXSPLICE_OPENWEBUI_TOKEN','CTXSPLICE_LIVE_STATE']
    assert all(os.environ.get(k) for k in required)
    client=OpenWebUIClient(os.environ['CTXSPLICE_LIVE_URL'],os.environ['CTXSPLICE_OPENWEBUI_TOKEN'],
        allow_http=os.environ.get('CTXSPLICE_LIVE_ALLOW_HTTP')=='1')
    try:
        client.connect();assert client.version=='0.13.4'
        store=ManifestStore(os.environ['CTXSPLICE_LIVE_STATE']);run=digest(str(store.path.resolve()))[:10]
        archive=Archive([Conversation('dates-'+run+'-'+str(i),'Synthetic historical '+str(i),
            [Message('u',None,'user','Synthetic question',1500000000),
             Message('a','u','assistant','First',1500000001),
             Message('b','u','assistant','Alternate',1500000002)],'b',project_id='dates',
             created_at=1500000000,updated_at=1600000000+i*100000000) for i in range(2)],
             [Project('dates','CtxSplice historical dates '+run)])
        sha=digest(archive.to_dict());state=store.load(client.identity,sha)
        plan=build_plan(client,archive,state,sha);assert plan['ready']
        # Lose the first successful response locally, without retrying the POST.
        from ctxsplice.connectors.openwebui import ConnectorError
        original_import=client.import_chats
        def interrupted(payloads):
            original_import(payloads)
            raise ConnectorError('response', 'Synthetic interrupted response')
        client.import_chats=interrupted
        result,state=execute_plan(client,archive,plan,state,store,approved_plan_id=plan['plan_id'])
        assert result['status']=='needs_review'
        client.import_chats=original_import
        state=store.load(client.identity,sha)
        plan=build_plan(client,archive,state,sha)
        assert plan['ready'] and plan['counts']['recoveries']==1 and plan['counts']['imports']==1
        result,state=execute_plan(client,archive,plan,state,store,approved_plan_id=plan['plan_id'])
        assert result['status']=='verified'
        ids={cid:v['destination_chat_id'] for cid,v in state['conversations'].items()}
        cid=archive.conversations[0].id
        state['conversations'][cid]['status']='unknown';store.save(state)
        state=store.load(client.identity,sha)
        plan=build_plan(client,archive,state,sha)
        assert plan['counts']['recoveries']==1 and plan['counts']['imports']==0
        result,state=execute_plan(client,archive,plan,state,store,approved_plan_id=plan['plan_id'])
        assert result['status']=='verified'
        assert ids=={cid:v['destination_chat_id'] for cid,v in state['conversations'].items()}
        folder=state['folders']['dates']['folder_id']
        rows=client.request('GET','/api/v1/chats/folder/'+folder+'/list?sort_by=updated_at&sort_dir=desc')
        assert [v['id'] for v in rows]==[ids[archive.conversations[1].id],ids[archive.conversations[0].id]]
        audit=audit_archive(client,archive,state,sha);assert audit['status']=='passed'
        plan=build_plan(client,archive,store.load(client.identity,sha),sha)
        assert plan['counts']['imports']==plan['counts']['create_folders']==0
        fd=os.open(store.path.with_name('acceptance-audit.json'),os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        with os.fdopen(fd,'w') as stream:json.dump(audit,stream,indent=2)
    finally:client.close()
