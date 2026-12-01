"""Strict readback checks with one explicit, lossy v0.13.4 content transformation.

Canonical source and outbound payloads are never changed. Diagnostics contain
field paths, types, lengths and hashes, never message bodies.
"""
from ..connectors.openwebui import ConnectorError
from ..models import digest


def inspect_chat(client, expected, chat_id):
    actual = client.chat(chat_id)
    mismatches, transformations = [], []

    def check(path, wanted, found):
        if wanted != found or type(wanted) is not type(found):
            item = {'field': path, 'expected_type': type(wanted).__name__,
                    'actual_type': type(found).__name__,
                    'expected_sha256': digest(wanted), 'actual_sha256': digest(found)}
            if isinstance(wanted, (str, list, dict)):
                item['expected_length'] = len(wanted)
            if isinstance(found, (str, list, dict)):
                item['actual_length'] = len(found)
            mismatches.append(item)

    check('id', chat_id, actual.get('id'))
    check('user_id', client.user_id, actual.get('user_id'))
    check('folder_id', expected.get('folder_id'), actual.get('folder_id'))
    for key in ('created_at', 'updated_at'):
        if key in expected:
            check(key, expected[key], actual.get(key))
    chat = actual.get('chat')
    wanted = expected['chat']
    if not isinstance(chat, dict) or not isinstance(chat.get('history'), dict):
        mismatches.append({'field': 'chat.history', 'reason': 'missing_or_invalid_history'})
    else:
        check('chat.title', wanted['title'], chat.get('title'))
        history = chat['history']; wh = wanted['history']; messages = history.get('messages')
        check('chat.history.currentId', wh['currentId'], history.get('currentId'))
        if not isinstance(messages, dict):
            mismatches.append({'field': 'chat.history.messages', 'reason': 'invalid_message_map'})
        else:
            check('chat.history.messages.ids', sorted(wh['messages']), sorted(messages))
            for mid, message in wh['messages'].items():
                found = messages.get(mid)
                prefix = 'chat.history.messages.' + mid
                if not isinstance(found, dict):
                    mismatches.append({'field': prefix, 'reason': 'missing_or_invalid_message'})
                    continue
                for key in ['id', 'role', 'parentId']:
                    check(prefix + '.' + key, message.get(key), found.get(key))
                text, value = message['content'], found.get('content')
                if (client.version == '0.13.4' and isinstance(text, str) and isinstance(value, str)
                        and '\x00' in text and value == text.replace('\x00', '')):
                    transformations.append({'field': prefix + '.content', 'kind': 'nul_removed',
                        'lossy': True, 'removed_codepoint': 'U+0000', 'removed_count': text.count('\x00'),
                        'expected_length': len(text), 'actual_length': len(value),
                        'expected_sha256': digest(text), 'actual_sha256': digest(value)})
                else:
                    check(prefix + '.content', text, value)
                children = found.get('childrenIds')
                if not isinstance(children, list) or any(not isinstance(v, str) for v in children):
                    mismatches.append({'field': prefix + '.childrenIds', 'reason': 'invalid_branch_links'})
                else:
                    check(prefix + '.childrenIds', sorted(message['childrenIds']), sorted(children))
                for key in ['timestamp', 'done']:
                    if key in message:
                        check(prefix + '.' + key, message[key], found.get(key))
    meta = actual.get('meta')
    for key in ['ctxsplice_project', 'ctxsplice_migration']:
        if key in expected.get('meta', {}):
            check('meta.' + key, expected['meta'][key], meta.get(key) if isinstance(meta, dict) else None)
    details = {'scope': 'supported user/assistant graph fields, folder, owner and expected metadata', 'destination_exists': True, 'destination_chat_id': chat_id,
               'mismatches': mismatches, 'transformations': transformations,
               'byte_exact': not mismatches and not transformations,
               'result': 'mismatch' if mismatches else ('verified_with_transformations' if transformations else 'exact'),
               'recovery_action': 'Review field differences; do not reimport' if mismatches else 'Reuse existing destination chat; do not reimport'}
    if mismatches:
        error = ConnectorError('verification', 'Imported chat differs at ' + mismatches[0]['field'])
        error.details = details
        raise error
    return details
