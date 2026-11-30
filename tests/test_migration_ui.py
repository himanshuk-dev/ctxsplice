"""Existing studio + synthetic remote API, exercised entirely over loopback."""
import json
from threading import Thread
import time
from urllib.parse import urlencode

import pytest

from ctxsplice.ui import StudioServer
from test_migration import target, SECRET
from test_ui import request, preview


@pytest.fixture
def studio(tmp_path):
    server = StudioServer(0, tmp_path / 'state')
    worker = Thread(target=server.serve_forever, daemon=True); worker.start()
    yield server
    server.shutdown(); server.server_close(); worker.join(timeout=3)


def connect(studio, target, csrf=None):
    body = urlencode({'_csrf': studio.token if csrf is None else csrf,
                      'url': f'http://127.0.0.1:{target.server_port}',
                      'credential': SECRET, 'allow_http': 'yes'}).encode()
    return request(studio, 'POST', '/api/migration/connect', body,
                   {'Content-Type':'application/x-www-form-urlencoded'}, authenticated=False)


def test_studio_native_credential_form_csrf_and_secret_redaction(studio, target):
    assert connect(studio, target, 'wrong')[0] == 400
    assert not target.calls
    status, headers, body = connect(studio, target)
    assert status == 200 and b'Connected' in body
    assert "frame-ancestors 'self'" in headers['Content-Security-Policy']
    status, _, raw = request(studio, 'GET', '/api/migration/status')
    assert status == 200 and json.loads(raw)['connected']
    assert SECRET.encode() not in raw + body
    assert request(studio, 'GET', '/api/migration/status', authenticated=False)[0] == 403
    assert request(studio, 'POST', '/api/migration/disconnect', b'{}')[0] == 200
    assert studio.migration.client is None


def test_studio_review_execute_verify_and_resume(studio, target):
    assert connect(studio, target)[0] == 200
    mapping = {'projects': {'p': 'Synthetic studio project'}, 'source_projects': {'source-garden': 'p'}}
    status, _, raw = preview(studio, {'mapping': mapping})
    assert status == 200
    ids = [c['id'] for c in json.loads(raw)['conversations']]
    payload = json.dumps({'conversation_ids': ids}).encode()
    status, _, raw = request(studio, 'POST', '/api/migration/plan', payload)
    assert status == 200
    plan = json.loads(raw)['plan']
    assert plan['ready'] and not target.chats and not target.folders
    assert request(studio, 'POST', '/api/migration/execute', b'{"plan_id":"wrong"}')[0] == 400
    status, _, _ = request(studio, 'POST', '/api/migration/execute', json.dumps({'plan_id':plan['plan_id']}).encode())
    assert status == 202
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        state = json.loads(request(studio, 'GET', '/api/migration/status')[2])
        if not state['running']:
            break
        time.sleep(.02)
    assert state['report']['status'] == 'verified'
    assert {e['stage'] for e in state['events']} == {'folder_creation','folder_mapping','import','verification'}
    for route in ['report','manifest']:
        raw = request(studio, 'GET', '/api/migration/' + route)[2]
        assert SECRET.encode() not in raw and b'grow herbs' not in raw
    status, _, raw = request(studio, 'POST', '/api/migration/plan', payload)
    assert status == 200 and json.loads(raw)['plan']['counts']['already_migrated'] == 1
    assert len(target.chats) == len(target.folders) == 1


def test_server_blocks_archive_changes_and_connections_while_running(studio, target):
    assert connect(studio, target)[0] == 200
    studio.migration.running = True
    try:
        assert request(studio, 'POST', '/api/reset')[0] == 409
        assert request(studio, 'POST', '/api/migration/disconnect', b'{}')[0] == 400
        assert request(studio, 'POST', '/api/migration/plan', b'{}')[0] == 400
    finally:
        studio.migration.running = False


def test_reset_invalidates_approved_plan_but_preserves_connection(studio, target):
    assert connect(studio, target)[0] == 200
    studio.migration.plan = {'plan_id':'old'}
    assert request(studio, 'POST', '/api/reset')[0] == 200
    assert studio.migration.plan is None and studio.migration.client is not None


def test_native_credential_document_keeps_origin_without_relaxing_csrf(studio, target):
    assert request(studio, 'GET', '/', authenticated=False)[1]['Referrer-Policy'] == 'same-origin'
    assert request(studio, 'GET', '/app.js', authenticated=False)[1]['Referrer-Policy'] == 'no-referrer'
    body = urlencode({'_csrf':studio.token, 'url':f'http://127.0.0.1:{target.server_port}',
                      'credential':SECRET, 'allow_http':'yes'}).encode()
    for origin in ['null','http://untrusted.invalid']:
        assert request(studio,'POST','/api/migration/connect',body,
                       {'Origin':origin,'Sec-Fetch-Site':'same-origin'},authenticated=False)[0] == 403
    assert not target.calls
    assert request(studio,'POST','/api/migration/connect',body,
                   {'Origin':studio.origin,'Sec-Fetch-Site':'same-origin'},authenticated=False)[0] == 200



def test_studio_supported_audit_download_and_checkpoint_unchanged(studio,target):
    test_studio_review_execute_verify_and_resume(studio,target)
    before=studio.migration.store.path.read_bytes()
    ids=[c.id for c in studio.preview_archive.conversations]
    posts=sum(m=='POST' for m,_ in target.calls)
    response=request(studio,'POST','/api/migration/audit',json.dumps({'conversation_ids':ids}).encode())
    assert response[0]==202
    deadline=time.monotonic()+5
    while time.monotonic()<deadline:
        state=json.loads(request(studio,'GET','/api/migration/status')[2])
        if not state['running']:break
        time.sleep(.02)
    assert state['audit_report']['status']=='passed'
    result=request(studio,'GET','/api/migration/audit-report')
    assert result[0]==200 and json.loads(result[2])['summary']['verified']==1
    assert studio.migration.store.path.read_bytes()==before
    assert sum(m=='POST' for m,_ in target.calls)==posts
    assert SECRET.encode() not in result[2]


def test_audit_rejects_missing_checkpoint_without_creating_state(studio,target):
    assert connect(studio,target)[0]==200
    assert preview(studio,{'mapping':{}})[0]==200
    ids=[c.id for c in studio.preview_archive.conversations]
    assert request(studio,'POST','/api/migration/audit',json.dumps({'conversation_ids':ids}).encode())[0]==400
    assert not studio.migration.store.path.exists()
