"""Export every graph node, rendering untrusted text as inert code blocks."""
import json
from ..models import stable_json


def _block(text):
    return ["    " + line for line in text.split("\n")] + [""]


class MarkdownDestination:
    def render(self, archive):
        result = {}
        for c in archive.conversations:
            lines = ["# Conversation", ""] + _block(c.title)
            lines += _block(json.dumps({"project": c.project_id, "current_node": c.current_node}))
            lines += ["All nodes are listed; parent IDs preserve branches.", ""]
            for index, m in enumerate(c.messages, 1):
                lines += [f"## Node {index}", ""]
                lines += _block(json.dumps({"id": m.id, "parent": m.parent_id,
                                           "role": m.role, "structural": m.structural}))
                lines += _block(m.text)
            lines += ["## Provenance", ""]
            lines += _block(stable_json([p.__dict__ for p in c.provenance]))
            result[f"markdown/{c.id}.md"] = "\n".join(lines)
        return result
