import copy
import json
from pathlib import Path
import stat
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

import pytest

from ctxsplice.adapters.chatgpt import ChatGPTSource
from ctxsplice.adapters.markdown import MarkdownDestination
from ctxsplice.adapters.openwebui import OpenWebUICandidate
from ctxsplice.cli import main
from ctxsplice.ingestion import load_json_bytes, read_export
from ctxsplice.models import BridgeError
from ctxsplice.pipeline import process, validate_mapping
from ctxsplice.privacy import PrivacyPolicy

FIXTURE = Path(__file__).parent / 'fixtures/chatgpt-synthetic.json'


@pytest.fixture
def records():
    return json.loads(FIXTURE.read_text())


def parse(records):
    return ChatGPTSource().parse(records, '0' * 64)[0]


def test_branches_and_structural_root(records):
    c = parse(records).conversations[0]
    assert len(c.messages) == 4
    assert c.current_node == 'b'
    assert {m.id for m in c.messages if m.parent_id == 'u'} == {'a', 'b'}
    assert next(m for m in c.messages if m.id == 'root').structural
    assert all(m.provenance[0].source_id == c.id for m in c.messages)


@pytest.mark.parametrize('kind', ['cycle', 'dangling', 'current', 'badmessage', 'timestamp'])
def test_malformed_graphs_fail(records, kind):
    c = records[0]
    if kind == 'cycle':
        c['mapping']['root']['parent'] = 'b'
    elif kind == 'dangling':
        c['mapping']['b']['parent'] = 'missing'
    elif kind == 'current':
        c['current_node'] = 'missing'
    elif kind == 'badmessage':
        c['mapping']['b']['message'] = 42
    else:
        c['mapping']['b']['message']['create_time'] = float('inf')
    with pytest.raises(BridgeError):
        parse(records)


def test_nontext_warns(records):
    records[0]['mapping']['u']['message']['content']['parts'].append({'image': 'not-migrated'})
    archive, warnings = ChatGPTSource().parse(records, '0' * 64)
    assert any('Non-text content omitted' in w for w in warnings)
    assert 'not-migrated' not in archive.conversations[0].messages[-1].text


def test_dedup_provenance_and_nonmutation(records):
    records.append(copy.deepcopy(records[0]))
    records[1]['id'] = 'duplicate'
    archive = parse(records)
    result, report = process(archive, PrivacyPolicy(), {})
    assert report['duplicates'] == 1
    assert len(result.conversations) == 1
    assert len(result.conversations[0].provenance) == 2
    assert all(len(m.provenance) == 2 for m in result.conversations[0].messages)
    assert 'gardener@example.invalid' in next(m.text for m in archive.conversations[0].messages if m.id == 'u')
    assert 'gardener@example.invalid' not in json.dumps(result.to_dict())


def test_dedup_does_not_merge_redaction_collisions(records):
    records.append(copy.deepcopy(records[0]))
    records[1]['mapping']['u']['message']['content']['parts'] = ['Email other@example.invalid. How should I grow herbs?']
    result, report = process(parse(records), PrivacyPolicy(), {})
    assert report['duplicates'] == 0
    assert len({c.id for c in result.conversations}) == 2
    assert len(MarkdownDestination().render(result)) == 2


def test_mapping_override_and_null(records):
    mapping = {'projects': {'p': 'Garden'}, 'source_projects': {'source-garden': 'p'}}
    result, report = process(parse(records), PrivacyPolicy(), mapping)
    assert result.conversations[0].project_id == 'p'
    mapping['conversations'] = {'synthetic-chat-1': None}
    result, report = process(parse(records), PrivacyPolicy(), mapping)
    assert result.conversations[0].project_id is None
    assert report['unmapped'] == 1


def test_distinct_project_routing_prevents_dedup(records):
    records.append(copy.deepcopy(records[0]))
    records[1]['id'] = 'second'
    result, report = process(parse(records), PrivacyPolicy(), {
        'projects': {'p': 'Garden'}, 'conversations': {'second': 'p'}})
    assert report['duplicates'] == 0
    assert len(result.conversations) == 2


@pytest.mark.parametrize('mapping', [{'projects': []}, {'source_projects': {'s': 'missing'}}, {'typo': {}}, {'conversations': {'x': []}}])
def test_invalid_mapping(mapping):
    with pytest.raises(BridgeError):
        validate_mapping(mapping)


def test_privacy_exclusions(records):
    for policy in [PrivacyPolicy(exclude_conversations=['synthetic-chat-1']),
                   PrivacyPolicy(exclude_projects=['source-garden'])]:
        archive, report = process(parse(records), policy, {})
        assert archive.conversations == []
        assert report['excluded'] == 1


def test_privacy_custom_and_defaults():
    text, count = PrivacyPolicy().redact('password=hunter2 sk-abcdefghijklmnop user@example.invalid')
    assert count == 3
    assert text.count('[REDACTED]') == 3
    assert PrivacyPolicy.from_dict({'patterns': ['SECRET']}).redact('SECRET')[0] == '[REDACTED]'
    with pytest.raises(BridgeError):
        PrivacyPolicy.from_dict({'patterns': ['[']})
    with pytest.raises(BridgeError):
        PrivacyPolicy.from_dict({'unknown': []})


@pytest.mark.parametrize('raw', [b'{"a":1,"a":2}', b'[NaN]', b'[1e999]', b'\xff', b'{'])
def test_bad_json(raw):
    with pytest.raises(BridgeError):
        load_json_bytes(raw)


def test_zip_roundtrip(tmp_path):
    path = tmp_path / 'export.zip'
    with ZipFile(path, 'w') as z:
        z.writestr('export/conversations.json', FIXTURE.read_bytes())
        z.writestr('unrelated.txt', 'not extracted')
    assert read_export(path) == read_export(FIXTURE)
    assert not (tmp_path / 'export').exists()


@pytest.mark.parametrize('name', ['../evil', '/evil', 'C:/evil', 'folder\\evil'])
def test_unsafe_zip_paths(tmp_path, name):
    path = tmp_path / 'bad.zip'
    with ZipFile(path, 'w') as z:
        z.writestr('conversations.json', '[]')
        z.writestr(name, 'payload')
    with pytest.raises(BridgeError):
        read_export(path)


def test_zip_symlink(tmp_path):
    path = tmp_path / 'bad.zip'
    with ZipFile(path, 'w') as z:
        z.writestr('conversations.json', '[]')
        info = ZipInfo('link')
        info.create_system = 3
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        z.writestr(info, 'target')
    with pytest.raises(BridgeError):
        read_export(path)


def test_zip_ambiguous_and_bomb(tmp_path):
    path = tmp_path / 'bad.zip'
    with ZipFile(path, 'w') as z:
        z.writestr('a/conversations.json', '[]')
        z.writestr('b/conversations.json', '[]')
    with pytest.raises(BridgeError):
        read_export(path)
    with ZipFile(path, 'w', compression=ZIP_DEFLATED) as z:
        z.writestr('conversations.json', ' ' * 100000)
    with pytest.raises(BridgeError):
        read_export(path)


def test_candidate_preserves_supported_branches(records):
    archive, _ = process(parse(records), PrivacyPolicy(), {})
    output = OpenWebUICandidate().render(archive)
    history = json.loads(output['openwebui-candidate.json'])[0]['chat']['history']
    assert history['currentId'] == 'b'
    assert history['messages']['u']['childrenIds'] == ['a', 'b']
    assert len(history['messages']) == 3
    assert history['messages']['u']['parentId'] is None
    assert 'root' not in history['messages']
    assert len(archive.conversations[0].messages) == 4


def test_dry_run_writes_nothing(tmp_path, capsys):
    output = tmp_path / 'out'
    assert main([str(FIXTURE), '--output', str(output)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report['dry_run'] is True
    assert report['redactions'] == 1
    assert list(tmp_path.iterdir()) == []
    assert 'gardener' not in json.dumps(report)


def test_write_deterministic_private_and_no_overwrite(tmp_path, capsys):
    first, second = tmp_path / 'first', tmp_path / 'second'
    for dest in (first, second):
        assert main([str(FIXTURE), '--write', '--output', str(dest), '--destination', 'openwebui-candidate']) == 0
        capsys.readouterr()
    a = {str(p.relative_to(first)): p.read_bytes() for p in first.rglob('*') if p.is_file()}
    b = {str(p.relative_to(second)): p.read_bytes() for p in second.rglob('*') if p.is_file()}
    assert a == b
    assert 'canonical.json' in a and 'report.json' in a
    assert all(p.stat().st_mode & 0o077 == 0 for p in first.rglob('*'))
    assert main([str(FIXTURE), '--write', '--output', str(first)]) == 2
    assert a == {str(p.relative_to(first)): p.read_bytes() for p in first.rglob('*') if p.is_file()}


def test_content_free_error(tmp_path, capsys):
    secret = tmp_path / 'sensitive-name.json'
    secret.write_text('{"sensitive-content":')
    assert main([str(secret)]) == 2
    result = capsys.readouterr()
    assert 'sensitive' not in result.err
    assert 'Traceback' not in result.err


def test_write_requires_output(capsys):
    assert main([str(FIXTURE), '--write']) == 2
    assert '--output' in capsys.readouterr().err


def test_markdown_keeps_untrusted_markup_inert(records):
    records[0]['title'] = '![tracking](https://example.invalid/image)\n<script>bad</script>'
    records[0]['mapping']['a']['message']['content']['parts'] = ['<script>bad</script>\n# heading']
    archive, _ = process(parse(records), PrivacyPolicy(), {})
    text = next(iter(MarkdownDestination().render(archive).values()))
    assert '\n    ![tracking]' in text
    assert '\n<script>' not in text
    assert '\n# heading' not in text


def test_large_sparse_zip_is_read_in_place(tmp_path):
    """A 1.75 GiB apparent archive without allocating gigabytes of test data."""
    path = tmp_path / 'large.zip'
    with path.open('wb') as stream:
        stream.seek(7 * 1024 * 1024 * 1024 // 4)
        stream.write(b'\0')
    with ZipFile(path, 'a') as archive:
        archive.writestr('conversations.json', FIXTURE.read_bytes())
    assert path.stat().st_size > 1.75 * 1024 ** 3
    assert read_export(path) == read_export(FIXTURE)


def test_attachment_limits_do_not_apply_to_skipped_members(tmp_path, monkeypatch):
    from ctxsplice import ingestion
    path = tmp_path / 'attachments.zip'
    with ZipFile(path, 'w', compression=ZIP_DEFLATED) as archive:
        archive.writestr('conversations.json', '[]')
        archive.writestr('attachments/large.txt', b'x' * 100_000)
    monkeypatch.setattr(ingestion, 'MAX_BYTES', 100)
    opened = []
    original = ZipFile.open

    def track(self, name, *args, **kwargs):
        opened.append(name.filename if hasattr(name, 'filename') else name)
        return original(self, name, *args, **kwargs)

    monkeypatch.setattr(ZipFile, 'open', track)
    assert read_export(path)[0] == []
    assert opened == ['conversations.json']


def test_selected_json_and_archive_remain_bounded(tmp_path, monkeypatch):
    from ctxsplice import ingestion
    path = tmp_path / 'bounded.zip'
    with ZipFile(path, 'w') as archive:
        archive.writestr('conversations.json', '[1,2,3,4,5]')
    monkeypatch.setattr(ingestion, 'MAX_BYTES', 4)
    with pytest.raises(BridgeError, match='JSON limit'):
        read_export(path)
    monkeypatch.setattr(ingestion, 'MAX_ZIP_BYTES', 10)
    with pytest.raises(BridgeError, match='archive limit'):
        read_export(path)


def test_twenty_numbered_parts_preserve_provenance(tmp_path, records):
    import hashlib
    path = tmp_path / 'split.zip'
    hashes = {}
    with ZipFile(path, 'w') as archive:
        # Physical ZIP order must not control conversation order.
        for i in reversed(range(20)):
            record = copy.deepcopy(records[0])
            record['id'] = f'conversation-{i}'
            raw = json.dumps([record]).encode()
            hashes[i] = hashlib.sha256(raw).hexdigest()
            archive.writestr(f'export/conversations-{i:03}.json', raw)
        archive.writestr('export/conversation_summaries.json', '{}')
        archive.writestr('export/export_manifest.json', '{}')
    data, sha = read_export(path)
    parsed, warnings = ChatGPTSource().parse(data, sha)
    assert len(parsed.conversations) == 20
    assert any("Loaded 20 numbered" in w for w in warnings)
    for i, conversation in enumerate(parsed.conversations):
        assert conversation.id == f'conversation-{i}'
        provenance = conversation.provenance[0]
        assert provenance.artifact_sha256 == hashes[i]
        assert provenance.record_index == 0
        assert provenance.source_member == f'export/conversations-{i:03}.json'
        assert all(m.provenance == [provenance] for m in conversation.messages)
    result, report = process(parsed, PrivacyPolicy(), {})
    assert report['duplicates'] == 19
    assert len(result.conversations[0].provenance) == 20


@pytest.mark.parametrize('names', [
    ['conversations-001.json'],
    ['conversations-000.json', 'conversations-002.json'],
    ['conversations-000.json', 'conversations-0000.json'],
    ['a/conversations-000.json', 'b/conversations-001.json'],
    ['conversations.json', 'conversations-000.json'],
    ['unrelated.json'],
])
def test_ambiguous_or_missing_numbered_parts_rejected(tmp_path, names):
    path = tmp_path / 'invalid-parts.zip'
    with ZipFile(path, 'w') as archive:
        for name in names:
            archive.writestr(name, '[]')
    with pytest.raises(BridgeError):
        read_export(path)


def test_numbered_parts_share_aggregate_budget(tmp_path, monkeypatch):
    from ctxsplice import ingestion
    path = tmp_path / 'split.zip'
    with ZipFile(path, 'w') as archive:
        archive.writestr('conversations-000.json', '[]')
        archive.writestr('conversations-001.json', '[]')
    monkeypatch.setattr(ingestion, 'MAX_BYTES', 3)
    with pytest.raises(BridgeError, match='combined'):
        read_export(path)


def test_every_numbered_part_is_validated(tmp_path):
    path = tmp_path / 'split.zip'
    for bad in ['{}', '{', '[NaN]']:
        with ZipFile(path, 'w') as archive:
            archive.writestr('conversations-000.json', '[]')
            archive.writestr('conversations-001.json', bad)
        with pytest.raises(BridgeError):
            read_export(path)


def test_split_digest_independent_of_zip_member_order(tmp_path):
    checks = []
    for i, order in enumerate([(0, 1), (1, 0)]):
        path = tmp_path / f'parts-{i}.zip'
        with ZipFile(path, 'w') as archive:
            for part in order:
                archive.writestr(f'conversations-{part:03}.json', '[]')
        checks.append(read_export(path))
    assert checks[0] == checks[1]


@pytest.mark.parametrize('template,expected', [('g-p-synthetic-garden','g-p-synthetic-garden'), ('g-custom-assistant',None), (None,None)])
def test_template_projects_distinct_from_custom_gpts(records, template, expected):
    records[0].pop('project_id')
    records[0]['conversation_template_id'] = template
    records[0]['memory_scope'] = 'project_enabled'
    c = parse(records).conversations[0]
    assert c.source_project_id == expected
    output, report = process(parse(records), PrivacyPolicy(), {})
    assert output.conversations[0].source_project_id == expected
    assert output.conversations[0].project_id is None
    assert report['project_linked_conversations'] == int(expected is not None)
    assert report['without_exported_project_link'] == int(expected is None)


def test_conflicting_project_references_fail(records):
    records[0]['conversation_template_id'] = 'g-p-different'
    with pytest.raises(BridgeError, match='Conflicting'):
        parse(records)


def test_template_source_mapping_names_destination(records):
    records[0].pop('project_id')
    records[0]['conversation_template_id'] = 'g-p-synthetic-garden'
    archive, report = process(parse(records), PrivacyPolicy(), {
        'projects': {'garden': 'My Garden'}, 'source_projects': {'g-p-synthetic-garden':'garden'}})
    assert archive.projects[0].name == 'My Garden'
    assert archive.conversations[0].project_id == 'garden'
    assert report['unmapped'] == 0
