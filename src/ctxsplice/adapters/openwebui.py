"""Experimental candidate artifact, NOT a validated Open WebUI import contract."""
from ..models import stable_json


class OpenWebUICandidate:
    def render(self, archive):
        chats = []
        for c in archive.conversations:
            children = {m.id: [] for m in c.messages}
            for m in c.messages:
                if m.parent_id is not None:
                    children[m.parent_id].append(m.id)
            messages = {m.id: {"id": m.id, "parentId": m.parent_id,
                        "childrenIds": sorted(children[m.id]), "role": m.role,
                        "content": m.text, "timestamp": m.created_at}
                        for m in c.messages}
            chats.append({"id": c.id, "title": c.title, "chat": {
                "title": c.title, "history": {"messages": messages, "currentId": c.current_node}}})
        return {"openwebui-candidate.json": stable_json(chats) + "\n"}
