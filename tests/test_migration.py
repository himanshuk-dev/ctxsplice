"""Synthetic version-pinned HTTP integration; no external hosts or private data."""
import copy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from threading import Thread

import pytest

from ctxsplice.adapters.chatgpt import ChatGPTSource
from ctxsplice.cli import main
from ctxsplice.connectors.openwebui import ConnectorError, OpenWebUIClient, normalize_url
from ctxsplice.migration.engine import build_plan, execute_plan
from ctxsplice.migration.manifest import ManifestStore
from ctxsplice.models import Archive, BridgeError, Project
from ctxsplice.pipeline import process
from ctxsplice.privacy import PrivacyPolicy

FIXTURE = Path(__file__).parent / 'fixtures/chatgpt-synthetic.json'
SECRET = 'synthetic-api-secret-not-for-artifacts'


@pytest.fixture
def target():
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def send(self, value, status=200, kind='application/json'):
            raw = value.encode() if isinstance(value, str) else json.dumps(value).encode()
            self.send_response(status); self.send_header('Content-Type', kind)
            self.send_header('Content-Length', str(len(raw))); self.end_headers(); self.wfile.write(raw)

        def do_GET(self):
            server = self.server
            server.calls.append(('GET', self.path))
            if self.headers.get('Authorization') != 'Bearer ' + SECRET:
                self.send({'detail': SECRET}, 401); return
            if server.rate_limit and self.path == '/api/version':
                server.rate_limit -= 1; self.send({}, 429); return
            if self.path == '/api/version':
                self.send({'version': server.version}); return
            if self.path == '/api/v1/auths/':
                self.send({'detail': 'A human session is required.'}, 403); return
            if self.path == '/api/v1/users/user/status':
                self.send({'id': server.user}); return
            if self.path == '/api/v1/folders/':
                self.send(list(server.folders.values())); return
            if self.path.startswith('/api/v1/folders/'):
                fid = self.path.rsplit('/', 1)[-1]
                self.send(server.folders.get(fid, {}), 200 if fid in server.folders else 404); return
            if self.path == '/api/v1/chats/all':
                self.send(getattr(server, 'export_override', None) or '\n'.join(json.dumps(c, ensure_ascii=False) for c in server.chats.values()), kind='application/x-ndjson'); return
            if self.path.startswith('/api/v1/chats/'):
                cid = self.path.rsplit('/', 1)[-1]
                self.send(server.chats.get(cid, {}), 200 if cid in server.chats else 404); return
            self.send({}, 404)

        def do_POST(self):
            server = self.server
            server.calls.append(('POST', self.path))
            if self.headers.get('Authorization') != 'Bearer ' + SECRET:
                self.send({'detail': SECRET}, 401); return
            body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            if server.denied:
                self.send({'detail': 'private secret ' + SECRET}, 403); return
            if self.path == '/api/v1/folders/':
                assert set(body) == {'name'}
                if any(f['name'] == body['name'] for f in server.folders.values()):
                    self.send({}, 400); return
                fid = 'folder-' + str(len(server.folders) + 1)
                record = {'id': fid, 'name': body['name'], 'user_id': server.user, 'write_access': True}
                server.folders[fid] = record
                if server.lose_folder_response:
                    server.lose_folder_response = False; self.send('{'); return
                self.send(record); return
            if self.path == '/api/v1/chats/import':
                server.import_requests += 1
                if server.import_requests == server.fail_import_number:
                    self.send({}, 403); return
                result = []
                for value in body['chats']:
                    cid = 'chat-' + str(len(server.chats) + 1)
                    record = copy.deepcopy(value)
                    record.update(id=cid, user_id=server.user)
                    if getattr(server, 'strip_nuls', False):
                        for message in record['chat']['history']['messages'].values():
                            message['content'] = message['content'].replace('\x00', '')
                    if server.clear_folder:
                        record['folder_id'] = None
                    server.chats[cid] = record; result.append(record)
                if server.lose_import_response:
                    server.lose_import_response = False; self.send('{'); return
                if server.reverse_results:
                    result.reverse()
                self.send(result); return
            self.send({}, 404)
    instance = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    instance.version = '0.13.4'; instance.user = 'synthetic-user'
    instance.folders = {}; instance.chats = {}; instance.calls = []
    instance.lose_import_response = instance.lose_folder_response = instance.denied = instance.clear_folder = instance.reverse_results = False
    instance.rate_limit = 0
    instance.import_requests = 0; instance.fail_import_number = -1
    thread = Thread(target=instance.serve_forever, daemon=True); thread.start()
    yield instance
    instance.shutdown(); instance.server_close(); thread.join(timeout=3)


@pytest.fixture
def archive():
    records = json.loads(FIXTURE.read_text())
    raw, _ = ChatGPTSource().parse(records, '0' * 64)
    return process(raw, PrivacyPolicy(), {'projects': {'garden': 'Synthetic garden'},
                                        'source_projects': {'source-garden': 'garden'}})[0]


def setup(target, archive, tmp_path):
    client = OpenWebUIClient(f'http://127.0.0.1:{target.server_port}', SECRET, allow_http=True, retries=0)
    client.connect()
    store = ManifestStore(tmp_path / 'private' / 'manifest.json')
    state = store.load(client.identity, 'synthetic-export-sha')
    plan = build_plan(client, archive, state, 'synthetic-export-sha')
    return client, store, state, plan


def execute(client, archive, store, state, plan, **kwargs):
    return execute_plan(client, archive, plan, state, store, approved_plan_id=plan['plan_id'], **kwargs)


def test_end_to_end_create_assign_verify_and_rerun_without_duplicates(target, archive, tmp_path):
    client, store, state, plan = setup(target, archive, tmp_path)
    before = copy.deepcopy(archive.to_dict())
    assert plan['counts']['create_folders'] == 1 and plan['counts']['imports'] == 1
    assert not any(method == 'POST' for method, _ in target.calls)
    assert plan == build_plan(client, archive, state, 'synthetic-export-sha')
    report, saved = execute(client, archive, store, state, plan)
    assert report['status'] == 'verified'
    assert len(target.chats) == len(target.folders) == 1
    chat = next(iter(target.chats.values()))
    assert chat['folder_id'] == next(iter(target.folders))
    assert chat['chat']['history']['messages']['u']['childrenIds'] == ['a', 'b']
    assert chat['chat']['history']['currentId'] == 'b'
    assert archive.to_dict() == before
    assert SECRET not in store.path.read_text() + json.dumps(report) + repr(client)
    assert 'grow herbs' not in store.path.read_text()
    assert store.path.stat().st_mode & 0o077 == 0
    loaded = store.load(client.identity, 'synthetic-export-sha')
    again = build_plan(client, archive, loaded, 'synthetic-export-sha')
    assert again['counts']['already_migrated'] == 1 and again['counts']['imports'] == 0
    assert execute(client, archive, store, loaded, again)[0]['status'] == 'verified'
    assert len(target.chats) == len(target.folders) == 1


def test_explicit_approval_and_immutable_plan_required(target, archive, tmp_path):
    client, store, state, plan = setup(target, archive, tmp_path)
    with pytest.raises(BridgeError, match='Approval'):
        execute_plan(client, archive, plan, state, store, approved_plan_id='not-approved')
    changed = copy.deepcopy(plan); changed['folders'][0]['name'] = 'Unexpected'
    with pytest.raises(BridgeError, match='Approval'):
        execute_plan(client, archive, changed, state, store, approved_plan_id=plan['plan_id'])
    assert not target.chats and not target.folders


def test_lost_import_response_reconciles_marker_without_second_post(target, archive, tmp_path):
    client, store, state, plan = setup(target, archive, tmp_path)
    target.lose_import_response = True
    report, saved = execute(client, archive, store, state, plan)
    assert report['status'] == 'needs_review'
    assert len(target.chats) == 1
    assert next(iter(saved['conversations'].values()))['status'] == 'unknown'
    resumed = build_plan(client, archive, saved, 'synthetic-export-sha')
    assert resumed['conversations'][0]['action'] == 'recover'
    assert execute(client, archive, store, saved, resumed)[0]['status'] == 'verified'
    assert len(target.chats) == 1
    assert sum(path == '/api/v1/chats/import' and method == 'POST' for method, path in target.calls) == 1


def test_unknown_import_without_match_blocks_blind_retry(target, archive, tmp_path):
    client, store, state, plan = setup(target, archive, tmp_path)
    target.lose_import_response = True
    _, saved = execute(client, archive, store, state, plan)
    target.chats.clear()
    resumed = build_plan(client, archive, saved, 'synthetic-export-sha')
    assert not resumed['ready']
    assert resumed['conversations'][0]['action'] == 'conflict'


def test_lost_folder_response_requires_explicit_choice(target, archive, tmp_path):
    client, store, state, plan = setup(target, archive, tmp_path)
    target.lose_folder_response = True
    report, saved = execute(client, archive, store, state, plan)
    assert report['status'] == 'needs_review' and len(target.folders) == 1
    assert not target.chats
    assert not build_plan(client, archive, saved, 'synthetic-export-sha')['ready']
    reviewed = build_plan(client, archive, saved, 'synthetic-export-sha', folder_choices={'garden': next(iter(target.folders))})
    assert reviewed['ready']
    assert execute(client, archive, store, saved, reviewed)[0]['status'] == 'verified'
    assert len(target.folders) == 1


def test_existing_folder_reuse_requires_ready_plan_approval(target, archive, tmp_path):
    target.folders['existing'] = {'id': 'existing', 'name': 'Synthetic garden', 'user_id': target.user, 'write_access': True}
    client, store, state, plan = setup(target, archive, tmp_path)
    assert plan['counts']['reuse_folders'] == 1
    assert execute(client, archive, store, state, plan)[0]['status'] == 'verified'
    assert len(target.folders) == 1


def test_duplicate_project_names_do_not_silently_merge(target, archive, tmp_path):
    second = copy.deepcopy(archive.conversations[0]); second.id = 'second'; second.project_id = 'other'
    archive.conversations.append(second); archive.projects.append(Project('other', 'Synthetic garden'))
    _, _, _, plan = setup(target, archive, tmp_path)
    assert not plan['ready'] and plan['counts']['conflicts'] == 2


def test_ambiguous_existing_folder_and_denied_write_are_conflicts(target, archive, tmp_path):
    target.folders.update({str(i): {'id': str(i), 'name': 'Synthetic garden', 'write_access': i == 0} for i in range(2)})
    client, _, state, plan = setup(target, archive, tmp_path)
    assert not plan['ready']
    assert not build_plan(client, archive, state, 'synthetic-export-sha', folder_choices={'garden': '1'})['ready']
    assert build_plan(client, archive, state, 'synthetic-export-sha', folder_choices={'garden': '0'})['ready']


def test_unmapped_source_project_requires_explicit_unassigned_choice(target, archive, tmp_path):
    archive.conversations[0].project_id = None; archive.projects = []
    client, store, state, plan = setup(target, archive, tmp_path)
    assert not plan['ready']
    plan = build_plan(client, archive, state, 'synthetic-export-sha', allow_unmapped=True)
    assert plan['ready'] and plan['counts']['unassigned'] == 1
    assert execute(client, archive, store, state, plan)[0]['status'] == 'verified'
    assert not target.folders and next(iter(target.chats.values()))['folder_id'] is None


def test_unassociated_chat_stays_unassigned(target, archive, tmp_path):
    archive.conversations[0].project_id = archive.conversations[0].source_project_id = None; archive.projects = []
    client, store, state, plan = setup(target, archive, tmp_path)
    assert plan['ready']
    assert execute(client, archive, store, state, plan)[0]['status'] == 'verified'
    assert not target.folders


def test_missing_or_changed_chat_requires_reimport_confirmation(target, archive, tmp_path):
    client, store, state, plan = setup(target, archive, tmp_path)
    _, saved = execute(client, archive, store, state, plan)
    cid = archive.conversations[0].id
    target.chats.clear()
    assert not build_plan(client, archive, saved, 'synthetic-export-sha')['ready']
    retry = build_plan(client, archive, saved, 'synthetic-export-sha', reimport=[cid])
    with pytest.raises(BridgeError, match='separate confirmation'):
        execute(client, archive, store, saved, retry)
    assert execute(client, archive, store, saved, retry, confirm_reimport=True)[0]['status'] == 'verified'


def test_changed_privacy_payload_is_not_silently_skipped(target, archive, tmp_path):
    client, store, state, plan = setup(target, archive, tmp_path)
    _, saved = execute(client, archive, store, state, plan)
    archive.conversations[0].messages[0].text = 'Changed text'
    assert not build_plan(client, archive, saved, 'synthetic-export-sha')['ready']


def test_backend_discarded_folder_is_not_success(target, archive, tmp_path):
    client, store, state, plan = setup(target, archive, tmp_path)
    target.clear_folder = True
    report, _ = execute(client, archive, store, state, plan)
    assert report['status'] == 'needs_review'
    assert report['error']['code'] == 'verification'


def test_response_order_does_not_misassign_chats(target, archive, tmp_path):
    second = copy.deepcopy(archive.conversations[0]); second.id = 'second'
    archive.conversations.append(second); target.reverse_results = True
    client, store, state, plan = setup(target, archive, tmp_path)
    report, _ = execute(client, archive, store, state, plan, batch_size=2)
    assert report['status'] == 'verified' and len(target.chats) == 2


def test_manifest_lock_account_and_revision_checks(target, archive, tmp_path):
    client, store, state, plan = setup(target, archive, tmp_path)
    with store.locked(), pytest.raises(BridgeError, match='locked'):
        execute(client, archive, store, state, plan)
    store.save(state)
    with pytest.raises(BridgeError, match='state changed'):
        execute(client, archive, store, state, plan)
    with pytest.raises(BridgeError, match='identity'):
        store.load('another-account', 'source')


def test_private_manifest_rejects_insecure_permissions_and_symlink(tmp_path):
    store = ManifestStore(tmp_path / 'state.json'); store.path.write_text('{}'); store.path.chmod(0o644)
    with pytest.raises(BridgeError, match='permissions'):
        store.load('identity', 'source')
    linked = ManifestStore(tmp_path / 'linked.json'); linked.path.symlink_to(store.path)
    with pytest.raises(BridgeError, match='symbolic'):
        linked.load('identity', 'source')


def test_client_auth_permission_version_and_rate_limit_errors_are_safe(target, archive, tmp_path):
    url = f'http://127.0.0.1:{target.server_port}'
    client = OpenWebUIClient(url, 'wrong', allow_http=True, retries=0)
    with pytest.raises(ConnectorError, match='authentication') as caught:
        client.connect()
    assert SECRET not in str(caught.value)
    target.version = '0.14.0'
    with pytest.raises(ConnectorError, match='0.13.4 only'):
        OpenWebUIClient(url, SECRET, allow_http=True).connect()
    target.version = '0.13.4'; target.rate_limit = 1
    OpenWebUIClient(url, SECRET, allow_http=True, retries=1).connect()
    client, store, state, plan = setup(target, archive, tmp_path)
    target.denied = True
    report, _ = execute(client, archive, store, state, plan)
    assert report['status'] == 'needs_review' and report['error']['http_status'] == 403
    assert SECRET not in json.dumps(report)
    assert sum(m == 'POST' for m, _ in target.calls) == 1


@pytest.mark.parametrize('url', ['http://127.0.0.1:3000','https://user:password@example.invalid',
                                  'https://example.invalid/?token=secret','https://example.invalid/#secret',
                                  'file:///tmp/private','https://example.invalid:bad'])
def test_unsafe_urls_rejected(url):
    with pytest.raises(BridgeError):
        normalize_url(url)


def test_cli_review_then_execute_keeps_offline_contract(target, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv('CTXSPLICE_OPENWEBUI_TOKEN', SECRET)
    mapping = tmp_path / 'mapping.json'; mapping.write_text(json.dumps({'projects': {'garden':'Synthetic garden'},'source_projects': {'source-garden':'garden'}}))
    args = ['migrate', '--input', str(FIXTURE), '--destination-url', f'http://127.0.0.1:{target.server_port}',
            '--allow-http-testing', '--manifest', str(tmp_path/'private-state.json'), '--project-map', str(mapping)]
    assert main(args + ['--dry-run']) == 0
    plan = json.loads(capsys.readouterr().out)
    assert not target.folders and not target.chats
    assert main(args + ['--execute','--approve',plan['plan_id']]) == 0
    assert json.loads(capsys.readouterr().out)['status'] == 'verified'
    assert main(args + ['--dry-run']) == 0
    again = json.loads(capsys.readouterr().out)
    assert again['counts']['imports'] == 0
    checkpoint=Path(args[args.index('--manifest')+1]);before=checkpoint.read_bytes()
    posts=sum(method=='POST' for method,_ in target.calls)
    assert main(args + ['--audit','--report',str(tmp_path/'audit.json')]) == 0
    audit=json.loads(capsys.readouterr().out)
    assert audit['status']=='passed' and checkpoint.read_bytes()==before
    assert sum(method=='POST' for method,_ in target.calls)==posts
    assert (tmp_path/'audit.json').stat().st_mode & 0o077 == 0
    assert main([str(FIXTURE), '--dry-run']) == 0
    assert json.loads(capsys.readouterr().out)['dry_run'] is True


def test_explicit_choice_can_reuse_differently_named_writable_folder(target, archive, tmp_path):
    target.folders['work'] = {'id':'work','name':'Different approved name','write_access':True}
    client, store, state, _ = setup(target, archive, tmp_path)
    plan = build_plan(client, archive, state, 'synthetic-export-sha', folder_choices={'garden':'work'})
    assert plan['ready'] and plan['folders'][0]['folder_name'] == 'Different approved name'
    report, saved = execute(client, archive, store, state, plan)
    assert report['status'] == 'verified' and len(target.folders) == 1
    assert build_plan(client, archive, saved, 'synthetic-export-sha')['counts']['imports'] == 0


def test_network_timeout_does_not_retry_write_and_errors_hide_transport_details():
    class FailingTransport:
        calls = 0
        def open(self, *_args, **_kwargs):
            self.calls += 1
            raise TimeoutError('internal secret ' + SECRET)
    client = OpenWebUIClient('https://example.invalid', SECRET, retries=2)
    transport = FailingTransport(); client._opener = transport
    with pytest.raises(ConnectorError) as caught:
        client.request('POST','/api/v1/chats/import',{'chats':[]})
    assert transport.calls == 1 and SECRET not in str(caught.value)
    with pytest.raises(ConnectorError):
        client.request('GET','/api/version')
    assert transport.calls == 4


def test_unsupported_roles_report_omissions_without_mutating_archive(target, archive, tmp_path):
    for m in archive.conversations[0].messages:
        if not m.structural:
            m.role = 'system'
    before = copy.deepcopy(archive.to_dict())
    client, store, state, plan = setup(target, archive, tmp_path)
    assert plan['counts']['unsupported'] == 1 and plan['counts']['imports'] == 0
    report, _ = execute(client, archive, store, state, plan)
    assert report['status'] == 'completed_with_omissions' and not target.chats
    assert archive.to_dict() == before


def test_unknown_project_definition_is_a_conflict(target, archive, tmp_path):
    archive.projects = []
    _, _, _, plan = setup(target, archive, tmp_path)
    assert not plan['ready'] and plan['folders'][0]['action'] == 'conflict'


def test_manifest_changed_on_disk_invalidates_old_review(target, archive, tmp_path):
    client, store, state, plan = setup(target, archive, tmp_path)
    on_disk = copy.deepcopy(state); on_disk['folders']['new'] = {'status':'unknown'};store.save(on_disk)
    with pytest.raises(BridgeError, match='state changed'):
        execute(client, archive, store, state, plan)
    assert not target.chats and not target.folders


def test_partial_failure_preserves_verified_earlier_batch_and_resumes_explicitly(target, archive, tmp_path):
    second = copy.deepcopy(archive.conversations[0]); second.id = 'second'
    archive.conversations.append(second)
    client, store, state, plan = setup(target, archive, tmp_path)
    target.fail_import_number = 2
    report, saved = execute(client, archive, store, state, plan)
    assert report['status'] == 'needs_review' and len(target.chats) == 1
    assert saved['conversations'][archive.conversations[0].id]['status'] == 'verified'
    assert saved['conversations']['second']['status'] == 'unknown'
    assert not build_plan(client, archive, saved, 'synthetic-export-sha')['ready']
    retry = build_plan(client, archive, saved, 'synthetic-export-sha', reimport=['second'])
    assert retry['counts']['imports'] == 1 and retry['counts']['already_migrated'] == 1
    assert execute(client, archive, store, saved, retry, confirm_reimport=True)[0]['status'] == 'verified'
    assert len(target.chats) == 2


@pytest.mark.parametrize('damage', ['owner','branch','timestamp','malformed'])
def test_readback_verification_rejects_corrupt_or_wrong_owner_chat(target, archive, tmp_path, damage):
    client, store, state, plan = setup(target, archive, tmp_path)
    _, saved = execute(client, archive, store, state, plan)
    chat = next(iter(target.chats.values()))
    if damage == 'owner':
        chat['user_id'] = 'another-user'
    elif damage == 'branch':
        chat['chat']['history']['currentId'] = 'a'
    elif damage == 'timestamp':
        chat['chat']['history']['messages']['u']['timestamp'] = 999
    else:
        chat['chat']['history']['messages'] = None
    fresh = build_plan(client, archive, saved, 'synthetic-export-sha')
    assert not fresh['ready'] and fresh['conversations'][0]['action'] == 'conflict'
    assert len(target.chats) == 1


def test_deleted_folder_does_not_turn_a_tracked_chat_into_a_false_skip(target, archive, tmp_path):
    client, store, state, plan = setup(target, archive, tmp_path)
    _, saved = execute(client, archive, store, state, plan)
    target.folders.clear()
    next(iter(target.chats.values()))['folder_id'] = None
    plan = build_plan(client, archive, saved, 'synthetic-export-sha', folder_choices={'garden':'create'})
    assert not plan['ready'] and plan['conversations'][0]['action'] == 'conflict'


def test_api_key_identity_uses_verified_user_route_not_human_session_route(target):
    client = OpenWebUIClient(f'http://127.0.0.1:{target.server_port}', SECRET, allow_http=True, retries=0)
    client.connect()
    assert client.user_id == target.user
    assert ('GET','/api/v1/users/user/status') in target.calls
    assert ('GET','/api/v1/auths/') not in target.calls
    assert not any(method == 'POST' for method, _ in target.calls)


def test_nul_normalization_import_recovery_and_rerun(target, archive, tmp_path):
    target.strip_nuls = True
    archive.conversations[0].messages[1].text = 'Synthetic\x00question\x00with\x00separators'
    client, store, state, plan = setup(target, archive, tmp_path)
    report, state = execute(client, archive, store, state, plan)
    assert report['status'] == 'verified_with_transformations'
    cid = archive.conversations[0].id
    record = state['conversations'][cid]
    assert record['verification']['transformations'][0]['removed_count'] == 3
    assert '\x00' in archive.conversations[0].messages[1].text
    record['status'] = 'unknown'  # Existing pre-fix manifest, not a new import.
    record.pop('verification')
    store.save(state)
    posts = sum(method == 'POST' for method, _ in target.calls)
    plan = build_plan(client, archive, state, 'synthetic-export-sha')
    assert next(o for o in plan['conversations'] if o['conversation_id'] == cid)['action'] == 'recover'
    report, state = execute(client, archive, store, state, plan)
    assert report['status'] == 'verified_with_transformations'
    assert sum(method == 'POST' for method, _ in target.calls) == posts
    state = store.load(client.identity, 'synthetic-export-sha')  # Restart-equivalent durable reload.
    assert build_plan(client, archive, state, 'synthetic-export-sha')['counts']['imports'] == 0


def test_recovery_plan_preserves_95_chats_15_folders_and_156_pending(target, tmp_path):
    from ctxsplice.models import Conversation, Message, Provenance, Project, digest
    from ctxsplice.migration.engine import candidate_chats, payload_fingerprint
    conversations = []
    projects = [Project('project-' + str(i), 'Synthetic project ' + str(i)) for i in range(15)]
    for i in range(252):
        text = 'Synthetic question' + ('\x00A\x00B\x00' if i == 95 else '')
        conversations.append(Conversation('synthetic-' + str(i), 'Synthetic chat ' + str(i),
            [Message('u', None, 'user', text, 100.0), Message('a', 'u', 'assistant', 'First', 101.0),
             Message('b', 'u', 'assistant', 'Alternative', 102.0)], 'b',
            source_project_id='source-' + str(i % 15), project_id=projects[i % 15].id,
            provenance=[Provenance('synthetic', '0'*64, i, 'original-' + str(i))]))
    archive = Archive(conversations, projects)
    client, store, state, _ = setup(target, archive, tmp_path)
    folder_map = {}
    for project in projects:
        fid = 'existing-folder-' + project.id
        folder_map[project.id] = fid
        target.folders[fid] = {'id':fid, 'name':project.name,'user_id':target.user,'write_access':True}
        state['folders'][project.id] = {'status':'mapped','name':project.name,'folder_id':fid}
    for i, chat in enumerate(candidate_chats(archive, folder_map)[:96]):
        cid = chat['id']; did = 'existing-chat-' + str(i); marker = 'marker-' + str(i)
        state['conversations'][cid] = {'status':'unknown' if i == 95 else 'verified',
            'destination_chat_id':did, 'payload_fingerprint':payload_fingerprint(chat), 'marker':marker,
            'project_id':conversations[i].project_id}
        chat['meta']['ctxsplice_migration'] = {'schema_version':1,'marker':marker}
        chat.update(id=did, user_id=target.user)
        for message in chat['chat']['history']['messages'].values():
            message['content'] = message['content'].replace('\x00', '')
        target.chats[did] = chat
    store.save(state)
    plan = build_plan(client, archive, state, 'synthetic-export-sha')
    from collections import Counter
    assert Counter(o['action'] for o in plan['conversations']) == {'skip':95,'recover':1,'import':156}
    assert plan['counts']['reuse_folders'] == 15 and plan['counts']['create_folders'] == 0
    report, state = execute(client, archive, store, state, plan)
    assert report['status'] == 'verified_with_transformations'
    assert report['summary'] == {'verified':252,'unresolved':0,'remaining':0,'lossy_conversations':1}
    assert len(target.chats) == 252 and len(target.folders) == 15
    assert target.import_requests == 156
    before = len([c for c in target.calls if c[0] == 'POST'])
    restored = store.load(client.identity, 'synthetic-export-sha')
    plan = build_plan(client, archive, restored, 'synthetic-export-sha')
    assert plan['counts']['imports'] == 0
    execute(client, archive, store, restored, plan)
    assert len([c for c in target.calls if c[0] == 'POST']) == before


@pytest.mark.parametrize('field,value', [
    ('content', 'Unexpected corruption'), ('role', 'system'), ('id', 'different'),
    ('parentId', 'missing'), ('childrenIds', ['unexpected']), ('timestamp', 999),
    ('done', False)])
def test_normalization_never_masks_unrelated_fields(field, value):
    from types import SimpleNamespace
    from ctxsplice.migration.engine import verify_chat
    expected = {'folder_id':'f', 'meta':{'ctxsplice_project':{'id':'p','name':'Synthetic'}},
        'chat':{'title':'Synthetic', 'history':{'currentId':'a', 'messages':{
            'u':{'id':'u','role':'user','content':'A\x00B\x00C\x00','parentId':None,'childrenIds':['a'],'timestamp':100},
            'a':{'id':'a','role':'assistant','content':'Reply','parentId':'u','childrenIds':[],'timestamp':101,'done':True}}}}}
    actual = copy.deepcopy(expected);actual.update(id='d',user_id='owner')
    actual['chat']['history']['messages']['u']['content']='ABC'
    actual['chat']['history']['messages']['a'][field]=value
    client=SimpleNamespace(version='0.13.4',user_id='owner',chat=lambda _:actual)
    with pytest.raises(ConnectorError) as exc:
        verify_chat(client,expected,'d')
    assert any(item['field'].endswith('.'+field) for item in exc.value.details['mismatches'])
    assert exc.value.details['transformations'][0]['removed_count']==3
    assert 'Unexpected corruption' not in json.dumps(exc.value.details)


def test_normalization_is_version_scoped_and_requires_exact_remainder():
    from types import SimpleNamespace
    from ctxsplice.migration.engine import verify_chat
    expected={'folder_id':None,'meta':{'ctxsplice_project':None},'chat':{'title':'Synthetic','history':{
        'currentId':'u','messages':{'u':{'id':'u','role':'user','content':'A\x00B','parentId':None,'childrenIds':[]}}}}}
    actual=copy.deepcopy(expected);actual.update(id='d',user_id='owner')
    actual['chat']['history']['messages']['u']['content']='AB'
    client=SimpleNamespace(version='other',user_id='owner',chat=lambda _:actual)
    with pytest.raises(ConnectorError):verify_chat(client,expected,'d')
    client.version='0.13.4'
    assert verify_chat(client,expected,'d')['result']=='verified_with_transformations'
    actual['chat']['history']['messages']['u']['content']='A B'
    with pytest.raises(ConnectorError):verify_chat(client,expected,'d')


@pytest.mark.parametrize('problem', [None, 'duplicate', 'missing', 'invalid_export', 'content'])
def test_supported_readonly_audit_and_failures(target, archive, tmp_path, problem):
    from ctxsplice.migration.audit import audit_archive
    archive.conversations[0].messages[1].text += '\u2028separator\u2029next\u0085line'
    client, store, state, plan = setup(target, archive, tmp_path)
    report, state = execute(client, archive, store, state, plan)
    assert report['status']=='verified'
    cid=next(iter(target.chats))
    if problem=='duplicate':
        target.chats['duplicated']=copy.deepcopy(target.chats[cid]);target.chats['duplicated']['id']='duplicated'
    elif problem=='missing':target.chats[cid]['meta'].pop('ctxsplice_migration')
    elif problem=='invalid_export':target.export_override='{"incomplete":'
    elif problem=='content':target.chats[cid]['chat']['history']['messages']['u']['content']='Corrupted'
    before=store.path.read_bytes();posts=sum(m=='POST' for m,_ in target.calls)
    result=audit_archive(client, archive, state, 'synthetic-export-sha')
    assert result['status']==('passed' if problem is None else 'needs_review')
    assert store.path.read_bytes()==before
    assert sum(m=='POST' for m,_ in target.calls)==posts
    if problem=='duplicate':assert result['summary']['duplicate_markers']==1
    if problem=='missing':assert result['summary']['missing_markers']==1
    if problem=='invalid_export':
        assert not result['marker_scan']['complete']
        assert result['summary']['duplicate_markers'] is None
    assert SECRET not in json.dumps(result)
    assert 'separator' not in json.dumps(result)


def test_lost_response_reconciliation_handles_unicode_ndjson(target, archive, tmp_path):
    archive.conversations[0].messages[1].text+='\u2028A\u2029B\u0085C'
    client,store,state,plan=setup(target,archive,tmp_path)
    target.lose_import_response=True
    report,state=execute(client,archive,store,state,plan)
    assert report['status']=='needs_review'
    plan=build_plan(client,archive,state,'synthetic-export-sha')
    assert plan['ready'] and plan['counts']['recoveries']==1
    posts=target.import_requests
    report,state=execute(client,archive,store,state,plan)
    assert report['status']=='verified' and target.import_requests==posts


def test_port_in_use_reports_original_bind_error():
    from ctxsplice.ui import StudioServer
    server=StudioServer(0)
    try:
        with pytest.raises(OSError):StudioServer(server.server_port)
    finally:server.server_close()



def test_recheck_failure_does_not_report_stale_verified_status(target, archive, tmp_path):
    client, store, state, plan = setup(target, archive, tmp_path)
    _, state = execute(client, archive, store, state, plan)
    plan = build_plan(client, archive, state, 'synthetic-export-sha')
    cid = archive.conversations[0].id
    did = state['conversations'][cid]['destination_chat_id']
    history = copy.deepcopy(state['conversations'][cid])
    target.chats[did]['chat']['history']['messages']['u']['content'] = 'Changed after review'
    posts = target.import_requests
    result, state = execute(client, archive, store, state, plan)
    assert result['status'] == 'needs_review'
    assert result['summary']['verified'] == 0 and result['summary']['unresolved'] == 1
    assert state['conversations'][cid]['status'] == 'unknown'
    assert state['conversations'][cid]['destination_chat_id'] == did
    assert state['conversations'][cid]['marker'] == history['marker']
    assert result['conversations'][0]['verification']['mismatches'][0]['field'].endswith('.content')
    assert target.import_requests == posts
