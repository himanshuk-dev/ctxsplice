import copy
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from ctxsplice.adapters.chatgpt import ChatGPTSource
from ctxsplice.adapters.openwebui import OpenWebUICandidate
from ctxsplice.cli import main
from ctxsplice.exports import select_archive, selection_report, render_files
from ctxsplice.models import BridgeError
from ctxsplice.pipeline import process
from ctxsplice.privacy import PrivacyPolicy

FIXTURE = Path(__file__).parent / 'fixtures/chatgpt-synthetic.json'


@pytest.fixture
def archive():
    records = json.loads(FIXTURE.read_text())
    other = copy.deepcopy(records[0])
    other['id'] = 'not-in-project'
    other['project_id'] = None
    other['title'] = 'EXCLUDED_SYNTHETIC_TITLE'
    other['mapping']['u']['message']['content']['parts'] = ['EXCLUDED_SYNTHETIC_TEXT']
    records.append(other)
    raw, _ = ChatGPTSource().parse(records,'0' * 64)
    return process(raw,PrivacyPolicy(),{'projects':{'garden':'Example Garden'},'source_projects':{'source-garden':'garden'}})


def test_selection_only_exports_requested_conversations(archive):
    original, report = archive
    selected = select_archive(original,[original.conversations[-1].id])
    assert len(selected.conversations) == 1
    assert len(original.conversations) == 2
    # Choose the project-linked record independently of sort order.
    selected = select_archive(original,[c.id for c in original.conversations if c.source_project_id])
    files = render_files(selected,selection_report(original,selected,report),True,{'garden':'existing-synthetic-folder'})
    assert 'EXCLUDED_SYNTHETIC' not in ''.join(files.values())
    candidate = json.loads(files['openwebui-candidate.json'])
    assert len(candidate) == 1
    assert candidate[0]['folder_id'] == 'existing-synthetic-folder'
    assert candidate[0]['meta']['ctxsplice_project']['name'] == 'Example Garden'
    index = json.loads(files['openwebui/project-index.json'])
    assert index[0]['project_name'] == 'Example Garden'
    assert index[0]['folder_id'] == 'existing-synthetic-folder'
    assert index[0]['file'] in files


@pytest.mark.parametrize('ids',[[],None,['unknown'],[5]])
def test_invalid_selection_rejected(archive, ids):
    with pytest.raises(BridgeError):
        select_archive(archive[0],ids)


def test_duplicate_selection_rejected(archive):
    cid = archive[0].conversations[0].id
    with pytest.raises(BridgeError):
        select_archive(archive[0],[cid,cid])


def test_deselect_project_removes_its_project_names(archive):
    original, report = archive
    selected = select_archive(original,[c.id for c in original.conversations if c.source_project_id is None])
    assert selected.projects == []
    report = selection_report(original,selected,report)
    assert report['not_selected'] == 1
    assert report['output_conversations'] == 1
    assert report['preview_report']['input_conversations'] == 2


def test_candidate_does_not_invent_folder_ids(archive):
    files = OpenWebUICandidate().render(archive[0])
    assert all(c['folder_id'] is None for c in json.loads(files['openwebui-candidate.json']))


@pytest.mark.parametrize('folders',[[],{'garden':None},{'garden':5}])
def test_folder_mapping_validation(folders):
    with pytest.raises(BridgeError):
        OpenWebUICandidate(folders)


def test_cli_project_only_and_nested_outputs(tmp_path,capsys):
    records = json.loads(FIXTURE.read_text())
    other = copy.deepcopy(records[0]); other['id']='other'; other['project_id']=None
    records.append(other)
    source = tmp_path / 'input.json'; source.write_text(json.dumps(records))
    mapping = tmp_path / 'map.json'; mapping.write_text(json.dumps({'projects':{'p':'Garden'},'source_projects':{'source-garden':'p'}}))
    folder = tmp_path / 'folders.json'; folder.write_text('{"p":"existing-target-folder"}')
    output = tmp_path / 'out'
    assert main([str(source),'--project-map',str(mapping),'--project-linked-only','--destination','openwebui-candidate','--openwebui-folder-map',str(folder),'--write','--output',str(output)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report['output_conversations'] == 1
    assert report['not_selected'] == 1
    assert len(list((output/'openwebui/projects').glob('*.json'))) == 1
    assert all(p.stat().st_mode & 0o077 == 0 for p in output.rglob('*'))


def test_candidate_reports_role_omissions_and_reconnects_ancestors(archive):
    source = archive[0]
    c = next(c for c in source.conversations if c.project_id)
    next(m for m in c.messages if m.id=='u').role = 'system'
    files = OpenWebUICandidate().render(source)
    report = json.loads(files['openwebui/candidate-report.json'])
    assert report['omitted_nodes'] == 3  # two structural roots and one system node
    candidate = next(c for c in json.loads(files['openwebui-candidate.json']) if c['chat']['title'] != 'EXCLUDED_SYNTHETIC_TITLE')
    messages = candidate['chat']['history']['messages']
    assert 'u' not in messages
    assert messages['a']['parentId'] is None
    assert messages['b']['parentId'] is None
    assert any(m.role=='system' for m in c.messages)
