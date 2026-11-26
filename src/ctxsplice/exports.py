"""Selection and offline export preparation; never communicates with a target."""
from .adapters.markdown import MarkdownDestination
from .adapters.openwebui import OpenWebUICandidate
from .models import Archive, BridgeError, stable_json


def select_archive(archive, ids):
    if not isinstance(ids, list) or any(not isinstance(i, str) for i in ids):
        raise BridgeError("Conversation selection must be an array of IDs")
    if not ids:
        raise BridgeError("Select at least one conversation")
    selected = set(ids)
    if len(selected) != len(ids):
        raise BridgeError("Duplicate selected conversation IDs")
    known = {c.id for c in archive.conversations}
    if not selected <= known:
        raise BridgeError("Selection does not match this preview; preview again")
    conversations = [c for c in archive.conversations if c.id in selected]
    projects = {c.project_id for c in conversations if c.project_id is not None}
    return Archive(conversations, [p for p in archive.projects if p.id in projects])


def render_files(archive, report, candidate=False, folder_map=None):
    result = MarkdownDestination().render(archive)
    result['canonical.json'] = stable_json(archive.to_dict()) + '\n'
    result['report.json'] = stable_json(report) + '\n'
    if candidate:
        result.update(OpenWebUICandidate(folder_map).render(archive))
    return result


def selection_report(archive, selected, report):
    return {
        'output_conversations': len(selected.conversations),
        'not_selected': len(archive.conversations) - len(selected.conversations),
        'project_linked_conversations': sum(c.source_project_id is not None for c in selected.conversations),
        'without_exported_project_link': sum(c.source_project_id is None for c in selected.conversations),
        'unmapped': sum(c.project_id is None for c in selected.conversations),
        'preview_report': report,
        'note': 'Privacy, redaction and deduplication counts in preview_report cover the full preview, not only this selection.',
    }
