"""HTTP contract tests use synthetic data and an ephemeral loopback port."""
from http.client import HTTPConnection
from io import BytesIO
import json
from pathlib import Path
from threading import Thread
from urllib.parse import quote
from zipfile import ZipFile

import pytest

from ctxsplice.ui import StudioServer

FIXTURE = Path(__file__).parent / 'fixtures/chatgpt-synthetic.json'


@pytest.fixture
def server():
    instance = StudioServer(0)
    thread = Thread(target=instance.serve_forever, daemon=True)
    thread.start()
    yield instance
    instance.shutdown()
    instance.server_close()
    thread.join(timeout=3)


def request(server, method, path, body=None, extra=None, authenticated=True):
    connection = HTTPConnection('127.0.0.1', server.server_port, timeout=5)
    headers = {'X-CtxSplice-Token': server.token} if authenticated else {}
    headers.update(extra or {})
    connection.request(method, path, body=body, headers=headers)
    response = connection.getresponse()
    result = response.status, dict(response.getheaders()), response.read()
    connection.close()
    return result


def preview(server, config=None, body=None, extension='json'):
    headers = {'X-CtxSplice-Format': extension, 'X-CtxSplice-Config': quote(json.dumps(config or {}))}
    return request(server, 'POST', '/api/preview', FIXTURE.read_bytes() if body is None else body, headers)


def test_page_assets_and_security_headers(server):
    status, headers, body = request(server, 'GET', '/', authenticated=False)
    assert status == 200
    assert server.token.encode() in body
    assert b'__SESSION_TOKEN__' not in body
    assert headers['Cache-Control'] == 'no-store'
    assert "frame-ancestors 'none'" in headers['Content-Security-Policy']
    for path in ['/app.css', '/app.js', '/demo.json']:
        assert request(server, 'GET', path, authenticated=False)[0] == 200
    assert request(server, 'GET', '/../../pyproject.toml')[0] == 404


def test_token_origin_and_host_protection(server):
    assert request(server, 'GET', '/api/download', authenticated=False)[0] == 403
    assert request(server, 'POST', '/api/reset', extra={'Origin': 'https://other.invalid'})[0] == 403
    assert request(server, 'GET', '/', extra={'Host': 'other.invalid'})[0] == 403
    assert request(server, 'POST', '/api/reset', extra={'Sec-Fetch-Site': 'cross-site'})[0] == 403
    # Opening the studio from an external link must still work.
    assert request(server, 'GET', '/', extra={'Sec-Fetch-Site': 'cross-site'})[0] == 200


def test_preview_download_and_reset(server):
    assert request(server, 'GET', '/api/download')[0] == 409
    status, _, raw = preview(server)
    assert status == 200
    data = json.loads(raw)
    assert data['report']['redactions'] == 1
    assert data['conversations'][0]['branches'] == 2
    assert data['conversations'][0]['messages'] == 3
    status, headers, bundle = request(server, 'GET', '/api/download')
    assert status == 200
    assert headers['Content-Type'] == 'application/zip'
    with ZipFile(BytesIO(bundle)) as archive:
        assert len(archive.namelist()) == 3
        assert b'gardener@example.invalid' not in archive.read('canonical.json')
        assert json.loads(archive.read('report.json'))['dry_run'] is True
    assert request(server, 'POST', '/api/reset')[0] == 200
    assert request(server, 'GET', '/api/download')[0] == 409


def test_zip_input_and_candidate(server):
    buffer = BytesIO()
    with ZipFile(buffer, 'w') as archive:
        archive.writestr('conversations.json', FIXTURE.read_bytes())
    assert preview(server, {'candidate': True}, buffer.getvalue(), 'zip')[0] == 200
    with ZipFile(BytesIO(request(server, 'GET', '/api/download')[2])) as output:
        assert 'openwebui-candidate.json' in output.namelist()


def test_custom_mapping_privacy_and_exclusions(server):
    config = {'mapping': {'projects': {'p': 'Garden'}, 'source_projects': {'source-garden': 'p'}}, 'privacy': {'patterns': []}}
    status, _, raw = preview(server, config)
    assert status == 200
    data = json.loads(raw)
    assert data['report']['redactions'] == 0
    assert data['conversations'][0]['project'] == 'p'
    assert data['source_projects'][0]['name'] == 'Garden'
    status, _, raw = preview(server, {'privacy': {'exclude_projects': ['source-garden']}})
    assert status == 200
    assert json.loads(raw)['conversations'] == []


@pytest.mark.parametrize('config', [{'mapping': {'projects': []}}, {'privacy': {'patterns': ['[']}}, {'candidate': 'yes'}])
def test_bad_config_clears_old_bundle(server, config):
    assert preview(server)[0] == 200
    assert preview(server, config)[0] == 400
    assert server.bundle is None


def test_malformed_and_oversized_upload(server):
    status, _, body = preview(server, body=b'{"private-content":')
    assert status == 400
    assert b'private-content' not in body
    assert preview(server, extension='exe')[0] == 400
    status, _, _ = request(server, 'POST', '/api/preview', b'', {'X-CtxSplice-Format': 'json', 'Content-Length': str(257 * 1024 * 1024)})
    assert status == 400


def test_studio_accepts_numbered_conversation_files(server):
    buffer = BytesIO()
    with ZipFile(buffer, 'w') as archive:
        archive.writestr('conversations-000.json', FIXTURE.read_bytes())
        archive.writestr('conversations-001.json', FIXTURE.read_bytes())
    status, _, raw = preview(server, body=buffer.getvalue(), extension='zip')
    assert status == 200
    report = json.loads(raw)['report']
    assert report['input_conversations'] == 2
    assert report['duplicates'] == 1
    with ZipFile(BytesIO(request(server, 'GET', '/api/download')[2])) as archive:
        canonical = json.loads(archive.read('canonical.json'))
    provenance = canonical['conversations'][0]['provenance']
    assert {p['source_member'] for p in provenance} == {'conversations-000.json', 'conversations-001.json'}


def test_project_groups_and_preview_beyond_one_hundred(server):
    import copy
    original = json.loads(FIXTURE.read_text())[0]
    original.pop('project_id')
    records = []
    for i in range(151):
        item = copy.deepcopy(original)
        item['id'] = f'synthetic-{i}'
        item['conversation_template_id'] = 'g-p-synthetic-garden' if i < 125 else None
        item['mapping']['u']['message']['content']['parts'] = [f'Synthetic question {i}']
        records.append(item)
    status, _, raw = preview(server, body=json.dumps(records).encode())
    assert status == 200
    data = json.loads(raw)
    assert len(data['conversations']) == 151
    assert data['source_projects'] == [{'id':'g-p-synthetic-garden', 'label':'Source project 01', 'name':None, 'count':125}]
    assert sum(c['source_project'] is None for c in data['conversations']) == 26
    assert data['report']['unmapped'] == 151
    assert data['report']['project_linked_conversations'] == 125


def test_mapped_project_names_do_not_merge_same_named_source_ids(server):
    import copy
    original = json.loads(FIXTURE.read_text())[0]
    records = []
    for i in range(2):
        c = copy.deepcopy(original)
        c['id'] = f'synthetic-{i}'
        c['project_id'] = f'source-{i}'
        records.append(c)
    mapping = {'projects': {'dest-0':'Garden', 'dest-1':'Garden'}, 'source_projects':{'source-0':'dest-0', 'source-1':'dest-1'}}
    status, _, raw = preview(server, {'mapping':mapping}, json.dumps(records).encode())
    assert status == 200
    data = json.loads(raw)
    assert len(data['source_projects']) == 2
    assert [p['name'] for p in data['source_projects']] == ['Garden','Garden']
    assert data['report']['source_projects'] == 2


def test_source_split_across_destinations_keeps_numbered_label(server):
    import copy
    records = json.loads(FIXTURE.read_text())
    records.append(copy.deepcopy(records[0]))
    records[1]['id'] = 'second'
    mapping = {'projects': {'a':'Garden A','b':'Garden B'}, 'conversations': {'synthetic-chat-1':'a','second':'b'}}
    status, _, raw = preview(server, {'mapping':mapping}, json.dumps(records).encode())
    assert status == 200
    data = json.loads(raw)
    assert data['source_projects'][0]['name'] is None
    assert data['source_projects'][0]['count'] == 2


def test_selected_export_excludes_unchecked_and_retains_names(server):
    import copy
    records = json.loads(FIXTURE.read_text())
    other = copy.deepcopy(records[0]); other['id']='loose'; other['project_id']=None
    other['title']='DO_NOT_EXPORT_SYNTHETIC'
    records.append(other)
    config = {'mapping':{'projects':{'p':'Example Garden'},'source_projects':{'source-garden':'p'}}}
    status, _, raw = preview(server,config,json.dumps(records).encode())
    assert status == 200
    data = json.loads(raw)
    ids = [c['id'] for c in data['conversations'] if c['source_project'] is not None]
    payload = json.dumps({'conversation_ids':ids,'candidate':True,'folder_map':{'p':'existing-folder'}}).encode()
    status, _, bundle = request(server,'POST','/api/export',payload)
    assert status == 200
    with ZipFile(BytesIO(bundle)) as output:
        assert all(b'DO_NOT_EXPORT_SYNTHETIC' not in output.read(name) for name in output.namelist())
        canonical = json.loads(output.read('canonical.json'))
        assert len(canonical['conversations']) == 1
        assert canonical['projects'][0]['name'] == 'Example Garden'
        report = json.loads(output.read('report.json'))
        assert report['not_selected'] == 1
        assert report['project_linked_conversations'] == 1
        candidate = json.loads(output.read('openwebui-candidate.json'))
        assert candidate[0]['folder_id'] == 'existing-folder'
    assert request(server,'POST','/api/export',json.dumps({'conversation_ids':[]}).encode())[0] == 400
    request(server,'POST','/api/reset')
    assert request(server,'POST','/api/export',payload)[0] == 400
