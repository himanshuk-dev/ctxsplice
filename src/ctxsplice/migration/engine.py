"""Plan before writes; checkpoint before non-idempotent operations; verify by reads."""
from collections import Counter
from copy import deepcopy

from ..adapters.openwebui import OpenWebUICandidate
from ..connectors.openwebui import ConnectorError
from ..connectors.base import MigrationClient
from ..models import BridgeError, digest
from .manifest import now, revision


def candidate_chats(archive, folder_map=None):
    # Reuse the offline adapter rather than maintaining a second target format.
    return OpenWebUICandidate(folder_map).chats(archive)


def payload_fingerprint(chat):
    value = deepcopy(chat)
    value['folder_id'] = None  # Folder IDs are verified separately.
    return digest(value)


def assert_folder(client, folder_id, name=None):
    folder = client.folder(folder_id)
    if (folder['id'] != folder_id or folder.get('write_access') is not True
            or (name is not None and folder['name'] != name)):
        raise ConnectorError('verification', 'Destination folder identity, name, or write access does not match the plan')
    return folder


def verify_chat(client, expected, chat_id):
    actual = client.chat(chat_id)
    if actual['id'] != chat_id or actual['user_id'] != client.user_id:
        raise ConnectorError('verification', 'Imported chat does not belong to the approved destination account')
    if actual.get('folder_id') != expected.get('folder_id'):
        raise ConnectorError('verification', 'Imported chat folder assignment does not match')
    chat = actual.get('chat')
    if not isinstance(chat, dict) or not isinstance(chat.get('history'), dict):
        raise ConnectorError('verification', 'Imported chat history is malformed')
    history = chat['history']
    wanted = expected['chat']['history']
    messages = history.get('messages')
    if not isinstance(messages, dict):
        raise ConnectorError('verification', 'Imported chat messages are malformed')
    if (chat.get('title') != expected['chat']['title']
            or history.get('currentId') != wanted['currentId']
            or set(messages) != set(wanted['messages'])):
        raise ConnectorError('verification', 'Imported title, message count, or active branch does not match')
    for mid, message in wanted['messages'].items():
        found = messages[mid]
        if (not isinstance(found, dict)
                or any(found.get(k) != message.get(k) for k in ['id', 'role', 'content', 'parentId'])
                or not isinstance(found.get('childrenIds'), list)
                or any(not isinstance(v, str) for v in found['childrenIds'])
                or sorted(found['childrenIds']) != sorted(message['childrenIds'])
                or ('timestamp' in message and found.get('timestamp') != message['timestamp'])):
            raise ConnectorError('verification', 'Imported message content, timestamp, or branch links do not match')
    if not isinstance(actual.get('meta'), dict) or actual['meta'].get('ctxsplice_project') != expected['meta']['ctxsplice_project']:
        raise ConnectorError('verification', 'Imported project metadata does not match')
    return actual


def build_plan(client: MigrationClient, archive, manifest, source_fingerprint, *, folder_choices=None,
               create_missing=True, allow_unmapped=False, reimport=None):
    """Read-only destination inspection. Returned plan contains no message bodies."""
    client.connect()
    if client.identity != manifest['destination_identity']:
        raise BridgeError('Migration manifest belongs to another destination/account')
    choices = {} if folder_choices is None else folder_choices
    reimport = [] if reimport is None else reimport
    if (not isinstance(choices, dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in choices.items())
            or not isinstance(reimport, list) or any(not isinstance(v, str) for v in reimport)):
        raise BridgeError('Invalid folder choices or reimport selection')
    ids = {c.id for c in archive.conversations}
    if not archive.conversations or not set(reimport) <= ids:
        raise BridgeError('Select known conversations before migration')
    folders = client.folders()
    projects = {p.id: p for p in archive.projects}
    used = sorted({c.project_id for c in archive.conversations if c.project_id is not None})
    if not set(choices) <= set(used):
        raise BridgeError('Folder choices reference projects outside this selection')
    names = Counter(projects[pid].name for pid in used if pid in projects)
    folder_ops = []
    for pid in used:
        p = projects.get(pid)
        op = {'project_id': pid, 'name': p.name if p else None, 'action': 'conflict', 'folder_id': None,
              'source_project_ids': sorted({c.source_project_id for c in archive.conversations
                                            if c.project_id == pid and c.source_project_id is not None})}
        recorded = manifest['folders'].get(pid, {})
        choice = choices.get(pid)
        if not p or not p.name.strip() or p.provenance != 'explicit-mapping':
            op['reason'] = 'Project needs an explicit verified display name'
        elif recorded.get('status') in {'creating', 'unknown'} and not choice and not recorded.get('folder_id'):
            op['reason'] = 'Folder creation outcome is unknown; explicitly choose a discovered folder before resuming'
        else:
            fid = choice if choice and choice != 'create' else recorded.get('folder_id') if not choice else None
            matches = [f for f in folders if f['name'] == p.name]
            if fid:
                try:
                    folder = assert_folder(client, fid, None if choice else recorded.get('destination_name', p.name))
                    op.update(action='reuse', folder_id=fid, folder_name=folder['name'], reason='Explicit or recorded destination ID')
                except ConnectorError as error:
                    op['reason'] = str(error)
            elif names[p.name] > 1:
                op['reason'] = 'Multiple canonical projects share this name; explicitly select distinct existing folders or rename the mapping'
            elif len(matches) == 1 and choice != 'create':
                try:
                    assert_folder(client, matches[0]['id'], p.name)
                    op.update(action='reuse', folder_id=matches[0]['id'], folder_name=matches[0]['name'], reason='Unique same-name folder; plan approval authorizes reuse')
                except ConnectorError as error:
                    op['reason'] = str(error)
            elif matches:
                op['reason'] = 'Folder name is ambiguous or already exists; choose an actual folder ID'
            elif create_missing:
                op.update(action='create', reason='Create missing named project folder after approval')
            else:
                op['reason'] = 'Missing folder creation is disabled'
        folder_ops.append(op)
    folder_map = {o['project_id']: o['folder_id'] for o in folder_ops if o['action'] == 'reuse'}
    creating_projects = {o['project_id'] for o in folder_ops if o['action'] == 'create'}
    supported = {c['id']: c for c in candidate_chats(archive, folder_map)}
    conversation_ops = []
    for conversation in archive.conversations:
        cid = conversation.id
        chat = supported.get(cid)
        op = {'conversation_id': cid, 'project_id': conversation.project_id,
              'source_project_id': conversation.source_project_id, 'action': 'import',
              'reimport': cid in reimport and cid in manifest['conversations']}
        if chat is None:
            op.update(action='unsupported', reason='No supported user/assistant messages')
        elif conversation.project_id is None and conversation.source_project_id is not None and not allow_unmapped:
            op.update(action='conflict', reason='Source project has no verified destination mapping; map it or explicitly permit unassigned import')
        else:
            op['payload_fingerprint'] = payload_fingerprint(chat)
            old = manifest['conversations'].get(cid)
            if old and cid not in reimport:
                if conversation.project_id in creating_projects:
                    op.update(action='conflict', reason='Tracked chat cannot be skipped into a not-yet-created folder; review an explicit reimport or existing mapping')
                elif old.get('payload_fingerprint') != op['payload_fingerprint']:
                    op.update(action='conflict', reason='Tracked payload changed; review an explicit reimport')
                else:
                    try:
                        did = old.get('destination_chat_id')
                        if not did and old.get('marker'):
                            matches = client.find_marker(old['marker'])
                            if len(matches) == 1:
                                did = matches[0]['id']
                        if not did:
                            raise ConnectorError('unknown', 'Prior import outcome is unknown; no blind retry; reconcile or explicitly approve reimport')
                        verify_chat(client, chat, did)
                        op.update(action='skip' if old.get('status') == 'verified' else 'recover', destination_chat_id=did)
                    except (ConnectorError, KeyError, TypeError):
                        op.update(action='conflict', reason='Tracked chat could not be verified; check destination state before explicitly reimporting')
        conversation_ops.append(op)
    counts = {'projects': len(used), 'conversations': len(conversation_ops),
              'create_folders': sum(o['action'] == 'create' for o in folder_ops),
              'reuse_folders': sum(o['action'] == 'reuse' for o in folder_ops),
              'imports': sum(o['action'] == 'import' for o in conversation_ops),
              'already_migrated': sum(o['action'] in {'skip', 'recover'} for o in conversation_ops),
              'unassigned': sum(c.project_id is None for c in archive.conversations),
              'unsupported': sum(o['action'] == 'unsupported' for o in conversation_ops),
              'reimports': sum(o['reimport'] and o['action'] == 'import' for o in conversation_ops),
              'conflicts': sum(o['action'] == 'conflict' for o in folder_ops + conversation_ops)}
    plan = {'schema_version': 1, 'destination': 'openwebui', 'version': client.version,
            'destination_identity': client.identity, 'destination_url': client.base_url, 'source_export_fingerprint': source_fingerprint,
            'archive_fingerprint': digest(archive.to_dict()), 'manifest_revision': revision(manifest),
            'folders': folder_ops, 'conversations': conversation_ops, 'counts': counts,
            'ready': counts['conflicts'] == 0,
            'warnings': ['No exactly-once guarantee: preserve this manifest; uncertain writes require reconciliation.',
                         'Only supported user/assistant text is imported; canonical data remains unchanged.']}
    plan['plan_id'] = digest(plan)
    return plan


def execute_plan(client: MigrationClient, archive, plan, manifest, store, *, approved_plan_id,
                 confirm_reimport=False, batch_size=1, progress=None):
    """Execute only an exact approved plan. Unknown writes are never retried."""
    progress = progress or (lambda _event: None)
    if approved_plan_id != plan.get('plan_id') or digest({k: v for k, v in plan.items() if k != 'plan_id'}) != plan['plan_id']:
        raise BridgeError('Approval does not match the reviewed migration plan')
    if not plan['ready'] or digest(archive.to_dict()) != plan['archive_fingerprint']:
        raise BridgeError('Migration plan has conflicts or the selected archive changed')
    if plan['counts']['reimports'] and not confirm_reimport:
        raise BridgeError('Explicit reimport requires separate confirmation; duplicates may be created')
    if isinstance(batch_size, bool) or not isinstance(batch_size, int) or not 1 <= batch_size <= 20:
        raise BridgeError('Batch size must be between 1 and 20')
    client.connect()
    if client.identity != plan['destination_identity'] or client.version != plan['version']:
        raise BridgeError('Destination or account changed; generate a new plan')
    with store.locked():
        current = store.load(client.identity, plan['source_export_fingerprint'])
        # A brand-new store has fresh timestamps. Compare persisted data only
        # when a store exists; the in-memory new manifest is the approved state.
        if store.path.exists() and revision(current) != plan['manifest_revision']:
            raise BridgeError('Migration state changed; generate a new plan')
        if revision(manifest) != plan['manifest_revision']:
            raise BridgeError('Migration state changed; generate a new plan')
        state = deepcopy(manifest)
        if plan['source_export_fingerprint'] not in state['source_export_fingerprints']:
            state['source_export_fingerprints'].append(plan['source_export_fingerprint'])
        store.save(state)  # Checkpoint storage must work before any target write.
        report = {'schema_version': 1, 'plan_id': plan['plan_id'], 'destination_identity': client.identity,
                  'started_at': now(), 'folders': [], 'conversations': [], 'status': 'running'}
        folder_map = {}
        try:
            for op in plan['folders']:
                pid = op['project_id']
                if op['action'] == 'reuse':
                    folder = assert_folder(client, op['folder_id'], op.get('folder_name', op['name']))
                else:
                    # Recheck discovery to avoid racing a newly created folder.
                    if any(f['name'] == op['name'] for f in client.folders()):
                        raise ConnectorError('conflict', 'Folder discovery changed; preview a new migration plan')
                    progress({'stage': 'folder_creation', 'project_id': pid})
                    state['folders'][pid] = {'status': 'creating', 'name': op['name']}
                    store.save(state)
                    try:
                        folder = client.create_folder(op['name'])
                    except ConnectorError:
                        state['folders'][pid]['status'] = 'unknown'
                        store.save(state)
                        raise
                state['folders'][pid] = {'status': 'mapped', 'name': op['name'], 'destination_name': folder['name'], 'folder_id': folder['id']}
                store.save(state)
                assert_folder(client, folder['id'], op.get('folder_name', op['name']))
                progress({'stage': 'folder_mapping', 'project_id': pid})
                folder_map[pid] = folder['id']
                report['folders'].append({'project_id': pid, 'folder_id': folder['id'], 'status': 'verified', 'action': op['action']})
            chats = {c['id']: c for c in candidate_chats(archive, folder_map)}
            pending = []
            for op in plan['conversations']:
                cid = op['conversation_id']
                if op['action'] == 'unsupported':
                    report['conversations'].append({'conversation_id': cid, 'status': 'unsupported'})
                elif op['action'] in {'skip', 'recover'}:
                    progress({'stage': 'verification', 'conversation_id': cid})
                    verify_chat(client, chats[cid], op['destination_chat_id'])
                    record = state['conversations'][cid]
                    record.update(status='verified', destination_chat_id=op['destination_chat_id'], verified_at=now(), error=None)
                    store.save(state)
                    report['conversations'].append({'conversation_id': cid, 'status': 'skipped_verified', 'destination_chat_id': op['destination_chat_id']})
                else:
                    pending.append(op)
            for start in range(0, len(pending), batch_size):
                batch = pending[start:start + batch_size]
                payloads = []
                for op in batch:
                    cid = op['conversation_id']
                    previous = state['conversations'].get(cid, {})
                    attempt = previous.get('attempt', 0) + 1
                    marker = digest([client.identity, cid, op['payload_fingerprint'], attempt])
                    older = list(previous.get('previous_chat_ids', []))
                    if previous.get('destination_chat_id'):
                        older.append(previous['destination_chat_id'])
                    state['conversations'][cid] = {'status': 'importing', 'payload_fingerprint': op['payload_fingerprint'],
                        'processed_graph_fingerprint': next(c.fingerprint() for c in archive.conversations if c.id == cid),
                        'project_id': op['project_id'], 'source_project_id': op['source_project_id'],
                        'marker': marker, 'attempt': attempt, 'previous_chat_ids': older, 'attempted_at': now()}
                    chat = deepcopy(chats[cid])
                    chat['meta']['ctxsplice_migration'] = {'schema_version': 1, 'marker': marker}
                    payloads.append(chat)
                store.save(state)  # Durable pending markers precede the POST.
                progress({'stage': 'import', 'count': len(batch)})
                try:
                    results = client.import_chats(payloads)
                    # Match by echoed marker, never rely on API array ordering.
                    by_marker = {}
                    expected_markers = {v['meta']['ctxsplice_migration']['marker'] for v in payloads}
                    if len(results) != len(batch) or len({v['id'] for v in results}) != len(results):
                        raise ConnectorError('response', 'Import result count or destination IDs do not match the approved batch')
                    for item in results:
                        meta = item.get('meta')
                        tracking = meta.get('ctxsplice_migration') if isinstance(meta, dict) else None
                        marker = tracking.get('marker') if isinstance(tracking, dict) else None
                        if not isinstance(marker, str) or marker not in expected_markers:
                            raise ConnectorError('response', 'Import returned an unexpected migration marker')
                        if marker in by_marker:
                            raise ConnectorError('response', 'Import returned duplicate migration markers')
                        by_marker[marker] = item
                    for op, payload in zip(batch, payloads):
                        cid = op['conversation_id']
                        record = state['conversations'][cid]
                        result = by_marker.get(record['marker'])
                        if not result:
                            raise ConnectorError('response', 'Import response lacks an expected migration marker; reconcile before retrying')
                        record.update(status='imported', destination_chat_id=result['id'])
                        store.save(state)
                        progress({'stage': 'verification', 'conversation_id': cid})
                        verify_chat(client, payload, result['id'])
                        record.update(status='verified', verified_at=now(), error=None)
                        store.save(state)
                        report['conversations'].append({'conversation_id': cid, 'status': 'verified', 'destination_chat_id': result['id']})
                except ConnectorError as error:
                    for op in batch:
                        record = state['conversations'][op['conversation_id']]
                        if record['status'] != 'verified':
                            record.update(status='unknown', error={'code': error.code, 'http_status': error.status})
                    store.save(state)
                    raise
            report['status'] = 'verified' if not any(o['action'] == 'unsupported' for o in plan['conversations']) else 'completed_with_omissions'
        except ConnectorError as error:
            report.update(status='needs_review', error={'code': error.code, 'message': str(error), 'http_status': error.status})
        finally:
            report['finished_at'] = now()
            # Report includes every selected outcome, even after an early stop.
            seen = {r['conversation_id'] for r in report['conversations']}
            for op in plan['conversations']:
                cid = op['conversation_id']
                if cid not in seen:
                    record = state['conversations'].get(cid, {})
                    report['conversations'].append({'conversation_id': cid, 'status': record.get('status', 'not_started'),
                                                     'destination_chat_id': record.get('destination_chat_id'), 'error': record.get('error')})
            report['counts'] = dict(Counter(r['status'] for r in report['conversations']))
            state['last_report'] = report
            store.save(state)
        return report, state
