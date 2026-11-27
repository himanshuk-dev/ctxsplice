"""Synthetic native-envelope regressions and optional actual upstream import code.

No network access, target API calls, or private export files are used by tests.
Set CTXSPLICE_OPENWEBUI_V0134_SOURCE to a directory containing the pinned upstream
DataControls.svelte to execute that actual Settings importer with a captured API.
"""
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

from ctxsplice.adapters.chatgpt import ChatGPTSource
from ctxsplice.adapters.openwebui import OpenWebUICandidate
from ctxsplice.exports import render_files
from ctxsplice.models import Archive, Conversation, Message, Project
from ctxsplice.pipeline import process
from ctxsplice.privacy import PrivacyPolicy

FIXTURES = Path(__file__).parent / 'fixtures'
CASES = FIXTURES / 'openwebui-v0.13.4'


def test_candidate_and_native_envelopes_have_same_routing_and_history():
    candidate = json.loads((CASES / 'candidate-envelope.json').read_text())[0]
    native = json.loads((CASES / 'native-envelope.json').read_text())[0]
    assert candidate['folder_id'] == native['folder_id']
    assert candidate['chat'] == native['chat']
    # These are the only additional native fields: none are needed for routing
    # in the upstream Settings function exercised by the integration test below.
    assert set(native) - set(candidate) == {
        'user_id', 'title', 'created_at', 'updated_at', 'share_id', 'archived',
        'pinned', 'variables', 'tasks', 'summary', 'current_message_id', 'context_usage',
    }


@pytest.fixture
def archive():
    return Archive([
        Conversation('synthetic-chat', 'Synthetic folder regression', [
            Message('root', None, 'structural', '', structural=True),
            Message('question', 'root', 'user', 'Plan a synthetic garden.', 1),
            Message('reply-a', 'question', 'assistant', 'Use a windowsill.', 2),
            Message('reply-b', 'question', 'assistant', 'Alternative: use a grow light.', 3),
        ], 'reply-b', 'g-p-source-only', 'garden')
    ], [Project('garden', 'Synthetic garden')])


def test_adapter_matches_minimal_native_import_envelope_without_mutating_canonical(archive):
    original = copy.deepcopy(archive.to_dict())
    files = render_files(archive, {}, True, {'garden': 'synthetic-existing-folder'})
    assert json.loads(files['openwebui-candidate.json']) == json.loads(
        (CASES / 'candidate-envelope.json').read_text())
    index = json.loads(files['openwebui/project-index.json'])
    assert json.loads(files[index[0]['file']]) == json.loads(files['openwebui-candidate.json'])
    assert json.loads(files['canonical.json']) == original
    assert archive.to_dict() == original
    assert 'root' in {m.id for m in archive.conversations[0].messages}


@pytest.mark.parametrize('mapping,expected', [
    (None, None), ({}, None),
    ({'g-p-source-only': 'wrong-source-key'}, None),
    ({'Synthetic garden': 'wrong-name-key'}, None),
    ({'unused': 'not-used'}, None),
    ({'garden': 'synthetic-existing-folder'}, 'synthetic-existing-folder'),
])
def test_only_explicit_canonical_project_mapping_assigns_a_folder(archive, mapping, expected):
    candidate = json.loads(OpenWebUICandidate(mapping).render(archive)['openwebui-candidate.json'])[0]
    assert candidate['folder_id'] == expected
    assert 'folder_id' not in candidate['chat']
    history = candidate['chat']['history']
    assert history['currentId'] == 'reply-b'
    assert history['messages']['question']['childrenIds'] == ['reply-a', 'reply-b']
    assert all(history['messages'][nid]['parentId'] == 'question' for nid in ['reply-a', 'reply-b'])


def test_privacy_and_omitted_ancestors_survive_mapped_candidate_export():
    records = json.loads((FIXTURES / 'chatgpt-synthetic.json').read_text())
    raw, _ = ChatGPTSource().parse(records, '0' * 64)
    archive, report = process(raw, PrivacyPolicy(), {
        'projects': {'garden': 'Synthetic garden'},
        'source_projects': {'source-garden': 'garden'},
    })
    # A tool node between a user and alternate reply must remain canonical but
    # be reconnected out of the candidate graph without losing the alternate.
    conversation = archive.conversations[0]
    conversation.messages.append(Message('tool', 'u', 'tool', 'Synthetic tool output'))
    next(m for m in conversation.messages if m.id == 'b').parent_id = 'tool'
    files = render_files(archive, report, True, {'garden': 'synthetic-existing-folder'})
    chat = json.loads(files['openwebui-candidate.json'])[0]
    history = chat['chat']['history']
    assert chat['folder_id'] == 'synthetic-existing-folder'
    assert history['currentId'] == 'b'
    assert history['messages']['b']['parentId'] == 'u'
    assert history['messages']['u']['childrenIds'] == ['a', 'b']
    assert '[REDACTED]' in history['messages']['u']['content']
    assert 'gardener@example.invalid' not in ''.join(files.values())
    canonical = json.loads(files['canonical.json'])['conversations'][0]
    assert next(m for m in canonical['messages'] if m['id'] == 'b')['parent_id'] == 'tool'
    assert {'root', 'tool'} <= {m['id'] for m in canonical['messages']}


def test_actual_v0134_settings_and_sidebar_importers_with_synthetic_formats():
    directory = os.environ.get('CTXSPLICE_OPENWEBUI_V0134_SOURCE')
    node = shutil.which('node')
    if not directory or not node:
        pytest.skip('Set CTXSPLICE_OPENWEBUI_V0134_SOURCE and install Node to run upstream importer integration')
    # Read upstream source explicitly supplied by the developer, never download
    # it during pytest. Missing/mismatched source should fail rather than skip.
    script = r'''
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const sourceDir = process.argv[1], fixtures = process.argv[2];
function extract(file, start, end) {
  const text = fs.readFileSync(path.join(sourceDir, file), 'utf8');
  const a = text.indexOf(start), b = text.indexOf(end, a);
  assert.ok(a >= 0 && b > a, `Unexpected upstream source structure: ${file}`);
  return text.slice(a, b);
}
const settings = extract('DataControls.svelte', 'const importChatsHandler =', 'const exportChats =');
const sidebar = extract('Sidebar.svelte', 'const importChatHandler =', 'const inputFilesHandler =');
let captured;
const api = async (_token, forms) => {captured = structuredClone(forms); return forms;};
const settingsHandler = new Function('importChats', 'localStorage', 'toast', 'refreshSidebar',
  settings + '; return importChatsHandler;')(api, {token:'synthetic'}, {success(){}}, async()=>{});
const sidebarHandler = new Function('importChats', 'localStorage', 'canImportChats', 'toast', 'initChatList',
  sidebar + '; return importChatHandler;')(api, {token:'synthetic'}, true, {error(){}}, ()=>{});
(async () => {
  for (const file of ['candidate-envelope.json', 'native-envelope.json', 'legacy-inner-chat.json']) {
    const input = JSON.parse(fs.readFileSync(path.join(fixtures, file), 'utf8'));
    const original = structuredClone(input);
    await settingsHandler(input);
    assert.equal(captured[0].folder_id, file === 'legacy-inner-chat.json' ? null : 'synthetic-existing-folder');
    assert.deepEqual(captured[0].chat.history, (input[0].chat || input[0]).history);
    assert.deepEqual(input, original);
    if (input[0].chat) {
      await sidebarHandler(input);
      assert.equal(captured[0].folder_id, null, 'Sidebar background import clears BOTH wrapper formats');
      await sidebarHandler(input, false, 'synthetic-drop-target');
      assert.equal(captured[0].folder_id, 'synthetic-drop-target');
    }
  }
})().catch(error => {console.error(error);process.exitCode=1;});
'''
    result = subprocess.run([node, '-e', script, directory, str(CASES)],
                            capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr


def test_actual_disposable_v0134_served_settings_bundle():
    bundle = os.environ.get('CTXSPLICE_OPENWEBUI_V0134_SETTINGS_BUNDLE')
    node = shutil.which('node')
    if not bundle or not node:
        pytest.skip('Set CTXSPLICE_OPENWEBUI_V0134_SETTINGS_BUNDLE for installed-frontend integration')
    # Execute the downloaded public production build's actual minified Settings
    # handler. No authentication, browser storage, network, or target writes occur.
    script = r'''
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const text = fs.readFileSync(process.argv[1], 'utf8');
const pattern = /\b\w+=async (\w+)=>\{const \w+=await (\w+)\(localStorage\.token,\1\.map\(/g;
let match, handler;
while ((match = pattern.exec(text))) {
  // The exact function ends at the next async arrow declaration; the map's
  // nested return objects also contain '},', so don't split on those.
  const suffix = text.slice(match.index).search(/},\w+=async\(/);
  if (suffix < 0) continue;
  const candidate = text.slice(match.index, match.index + suffix + 1);
  if (!candidate.includes('Successfully imported') || !candidate.includes('folder_id')) continue;
  const notify = candidate.match(/(\w+)\.success\(/)[1];
  const refresh = candidate.match(/await (\w+)\(localStorage\.token\)}/)[1];
  const expression = candidate.slice(candidate.indexOf('=') + 1);
  let captured;
  handler = new Function(match[2], 'localStorage', notify, refresh,
    'return (' + expression + ');')(
      async (_token, forms) => {captured = forms; return forms;},
      {token:'synthetic'}, {success(){}}, async()=>{});
  (async () => {
    for (const file of ['candidate-envelope.json','native-envelope.json','legacy-inner-chat.json']) {
      const records = JSON.parse(fs.readFileSync(path.join(process.argv[2],file),'utf8'));
      await handler(records);
      assert.equal(captured[0].folder_id, file === 'legacy-inner-chat.json' ? null : 'synthetic-existing-folder');
      assert.deepEqual(captured[0].chat.history, (records[0].chat || records[0]).history);
    }
  })().catch(error => {console.error(error);process.exitCode=1;});
  break;
}
assert.ok(handler, 'Actual served Settings import handler was not found; inspect the new bundle');
'''
    result = subprocess.run([node, '-e', script, bundle, str(CASES)],
                            capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr
