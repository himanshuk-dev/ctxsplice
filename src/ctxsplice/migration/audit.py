"""Independent destination integrity audit: GETs only, no checkpoint mutations."""
from collections import Counter
from copy import deepcopy

from ..connectors.openwebui import ConnectorError
from ..models import BridgeError, digest
from .engine import candidate_chats, payload_fingerprint, verify_chat, assert_folder
from .manifest import now


def audit_archive(client, archive, manifest, source_fingerprint, progress=None):
    progress = progress or (lambda _event: None)
    client.connect()
    if client.identity != manifest['destination_identity']:
        raise BridgeError('Audit destination/account differs from the checkpoint')
    if source_fingerprint not in manifest['source_export_fingerprints']:
        raise BridgeError('Audit source export differs from the checkpoint')
    report = {'schema_version': 1, 'operation': 'integrity_audit', 'status': 'running',
              'scope': 'selected canonical conversations and their checkpoint markers',
              'started_at': now(), 'checkpoint_revision': digest(manifest),
              'archive_fingerprint': digest(archive.to_dict()), 'source_export_fingerprint': source_fingerprint,
              'destination_identity': client.identity, 'conversations': [], 'folders': [], 'errors': []}
    folder_map = {}
    used_projects = {c.project_id for c in archive.conversations}
    for project in archive.projects:
        if project.id not in used_projects:
            continue
        row = manifest['folders'].get(project.id, {})
        try:
            if row.get('status') != 'mapped' or not row.get('folder_id'):
                raise ConnectorError('verification', 'Audit requires a recorded mapped folder')
            assert_folder(client, row['folder_id'], row.get('destination_name', row.get('name')))
            folder_map[project.id] = row['folder_id']
            report['folders'].append({'project_id': project.id, 'folder_id': row['folder_id'], 'status': 'verified'})
        except ConnectorError as error:
            report['errors'].append({'project_id': project.id, 'code': error.code, 'message': str(error)})
    chats = {c['id']: c for c in candidate_chats(archive, folder_map, manifest)}
    wanted = {}; destination_ids = []
    for conversation in archive.conversations:
        cid = conversation.id; record = manifest['conversations'].get(cid, {})
        row = {'conversation_id': cid, 'title': conversation.title,
               'source_ids': [p.source_id for p in conversation.provenance],
               'destination_chat_id': record.get('destination_chat_id'), 'status': 'unresolved'}
        try:
            if (record.get('status') != 'verified' or not record.get('destination_chat_id')
                    or not record.get('marker') or cid not in chats):
                raise ConnectorError('verification', 'Audit requires a verified tracked supported conversation')
            payload = deepcopy(chats[cid])
            if payload_fingerprint(payload) != record.get('payload_fingerprint'):
                raise ConnectorError('verification', 'Audit payload differs from the tracked payload')
            if record['marker'] in wanted:
                raise ConnectorError('verification', 'Checkpoint repeats a migration marker')
            wanted[record['marker']] = record['destination_chat_id']
            destination_ids.append(record['destination_chat_id'])
            payload['meta']['ctxsplice_migration'] = {'schema_version': 1, 'marker': record['marker']}
            row['verification'] = verify_chat(client, payload, record['destination_chat_id'])
            row['status'] = 'verified'
        except ConnectorError as error:
            row.update(error={'code': error.code, 'message': str(error), 'details': getattr(error, 'details', None)})
        report['conversations'].append(row)
        progress({'stage': 'audit_verification', 'conversation_id': cid})
    if len(destination_ids) != len(set(destination_ids)):
        report['errors'].append({'code': 'duplicate_destination_id', 'message': 'Checkpoint repeats a destination chat ID'})
    counts = Counter(); found_ids = {}; scan_complete = False
    try:
        for record in client.iter_chat_export():
            tracking = (record.get('meta') or {})
            tracking = tracking.get('ctxsplice_migration') if isinstance(tracking, dict) else None
            marker = tracking.get('marker') if isinstance(tracking, dict) else None
            if isinstance(marker, str) and marker in wanted and record.get('user_id') == client.user_id:
                counts[marker] += 1
                found_ids[marker] = record.get('id')
        scan_complete = True
    except ConnectorError as error:
        report['errors'].append({'code': error.code, 'message': str(error), 'stage': 'marker_export'})
    marker_results = []
    for marker, chat_id in wanted.items():
        marker_results.append({'destination_chat_id': chat_id,
                              'matches': counts[marker] if scan_complete else None,
                              'id_matches': found_ids.get(marker) == chat_id if scan_complete else None})
    report['marker_scan'] = {'complete': scan_complete, 'stats': dict(getattr(client, 'last_export_stats', {})),
                             'conversations': marker_results}
    verified = sum(r['status'] == 'verified' for r in report['conversations'])
    report['summary'] = {'selected': len(archive.conversations), 'verified': verified,
        'unresolved': len(archive.conversations) - verified, 'folders_verified': len(report['folders']),
        'missing_markers': sum(r['matches'] == 0 for r in marker_results) if scan_complete else None,
        'duplicate_markers': sum(r['matches'] > 1 for r in marker_results) if scan_complete else None,
        'lossy_conversations': sum(bool(r.get('verification', {}).get('transformations')) for r in report['conversations'])}
    markers_ok = len(wanted) == len(archive.conversations) and all(r['matches'] == 1 and r['id_matches'] for r in marker_results)
    report['status'] = ('passed' if verified == len(archive.conversations) and not report['errors'] and scan_complete and markers_ok else 'needs_review')
    report['finished_at'] = now()
    report['limitations'] = ['Marker uniqueness applies to this preserved checkpoint and selected account; unrelated manual copies or altered markers are not detected.',
                             'Conversation-level creation/update timestamps, attachments and unsupported roles are outside the current import contract.']
    return report
