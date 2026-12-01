"""Offline native chat envelopes; explicit folder IDs require a writable target.

Open WebUI v0.13.4 Settings/Data Controls forwards envelope-level folder_id.
Sidebar imports instead use the drop target. Keep folder_id outside chat, and
never infer it from a source project ID or project name.
"""
import re
from ..models import Archive, BridgeError, digest, stable_json


class OpenWebUICandidate:
    def __init__(self, folder_map=None):
        self.folder_map = {} if folder_map is None else folder_map
        if not isinstance(self.folder_map, dict) or any(
            not isinstance(k, str) or not k or not isinstance(v, str) or not v
            for k, v in self.folder_map.items()
        ):
            raise BridgeError("Open WebUI folder map must map project IDs to existing folder IDs")

    def chats(self, archive):
        """Build native chat envelopes for offline rendering or connected import."""
        names = {p.id:p.name for p in archive.projects}
        chats = []
        for c in archive.conversations:
            all_nodes = {m.id:m for m in c.messages}
            retained = {m.id:m for m in c.messages if not m.structural and m.role in {'user','assistant'}}
            if not retained:
                continue
            def parent(nid):
                while nid is not None and nid not in retained:
                    nid = all_nodes[nid].parent_id
                return nid
            children = {nid:[] for nid in retained}
            parents = {nid:parent(m.parent_id) for nid,m in retained.items()}
            for nid,pid in parents.items():
                if pid is not None:
                    children[pid].append(nid)
            messages = {}
            for nid,m in retained.items():
                item = {'id':nid, 'parentId':parents[nid], 'childrenIds':sorted(children[nid]),
                        'role':m.role, 'content':m.text}
                if m.created_at is not None:
                    item['timestamp'] = int(m.created_at)
                if m.role == 'assistant':
                    item['done'] = True
                messages[nid] = item
            current = parent(c.current_node)
            if current is None:
                current = next((nid for nid in reversed(list(retained)) if not children[nid]), next(iter(retained)))
            # The Settings importer forwards chat and envelope-level folder_id.
            # Row dates affect historical ordering, independently of message dates.
            chats.append({'id':c.id, 'chat': {'title':c.title, 'models':[],
                'history':{'messages':messages, 'currentId':current}},
                'folder_id':self.folder_map.get(c.project_id),
                'meta':{'ctxsplice_project':{'id':c.project_id, 'name':names.get(c.project_id)}}})
            c.validate()
            for key in ('created_at', 'updated_at'):
                if getattr(c, key) is not None:
                    chats[-1][key] = getattr(c, key)
        return chats

    def render(self, archive):
        chats = self.chats(archive)
        result = {'openwebui-candidate.json':stable_json(chats) + '\n'}
        result['openwebui/candidate-report.json'] = stable_json({
            'input_conversations':len(archive.conversations),
            'candidate_conversations':len(chats),
            'omitted_conversations':len(archive.conversations)-len(chats),
            'omitted_nodes':sum(m.structural or m.role not in {'user','assistant'} for c in archive.conversations for m in c.messages),
            'folder_assigned_conversations':sum(c['folder_id'] is not None for c in chats),
            'installed_target_validation':'not performed',
        }) + '\n'
        index = []
        for p in archive.projects:
            conversations = [c for c in archive.conversations if c.project_id == p.id]
            if not conversations:
                continue
            slug = re.sub(r'[^a-z0-9]+','-',p.name.lower()).strip('-')[:60] or 'project'
            path = 'openwebui/projects/' + slug + '--' + digest(p.id)[:24] + '.json'
            chats = self.chats(Archive(conversations,[p]))
            result[path] = stable_json(chats) + '\n'
            index.append({'project_id':p.id,'project_name':p.name, 'file':path,
                          'folder_id':self.folder_map.get(p.id), 'conversations':len(chats)})
        result['openwebui/project-index.json'] = stable_json(index) + '\n'
        result['openwebui/IMPORT-GUIDE.md'] = '''# Open WebUI candidate import guide

User-run synthetic tests on Open WebUI v0.13.4 confirmed titles, text, redaction,
alternative branches, and correct API folder assignment. Refresh the sidebar if
it has not displayed new membership. This particular output has not been read back
or verified on your installed target by offline file generation.

For offline file imports, use Settings -> Data Controls -> Import Chats. Sidebar
background/file-drop import replaces the file's folder_id with the drop target,
which is null outside a folder. The separate optional connected migration workflow
can create approved folders, import, and verify using authenticated APIs; generating
these files alone does not connect or create anything.

Chat imports do not create folders or restore project instructions or knowledge.
Create the destination folders with the exact project names in project-index.json.
To route automatically, supply a map of canonical project IDs to existing, writable
Open WebUI folder IDs before exporting. ChatGPT project IDs are not Open WebUI
folder IDs. Missing or inaccessible folders may cause imported chats to appear
outside folders. Without a folder map, import one project file at a time, then
move that batch into the matching folder manually. Folder names in this index
are instructions for the user; they do not create target folders.

Import JSON files, not this ZIP, canonical.json, or project-index.json. Use either
the combined openwebui-candidate.json OR the separate project files, not both.
Re-importing creates duplicate chats. Per-project files omit chats without a
mapped destination project; those remain in the combined candidate if selected.

Only user and assistant messages are included in candidates. Structural roots and
other roles are omitted and surviving nodes reconnected through their ancestors.
Canonical JSON and Markdown retain every original node. Chats without any user or
assistant messages are absent from candidates. Project names also appear in chat
metadata, but metadata alone does not guarantee visible folder names.

Reference: https://docs.openwebui.com/features/chat-conversations/data-controls/import-export/
'''
        return result
