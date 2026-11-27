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
