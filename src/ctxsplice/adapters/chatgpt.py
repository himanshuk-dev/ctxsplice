"""Provisional ChatGPT mapping parser, validated only against synthetic fixtures."""
import math
from ..models import Archive, BridgeError, Conversation, Message, Provenance


def _string(value):
    if not isinstance(value, str) or not value:
        raise BridgeError("Expected non-empty string identifier")
    return value


def _conversation_time(value):
    if value is None:
        return None
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or (isinstance(value, float) and not math.isfinite(value)) or not 1 <= value < 2**63):
        raise BridgeError("Invalid conversation timestamp")
    return int(value)  # Open WebUI row timestamps are whole Unix seconds.


class ChatGPTSource:
    def parse(self, data, artifact_sha256):
        if not isinstance(data, list):
            raise BridgeError("Expected conversation array")
        conversations = []
        warnings = set()
        if getattr(data, "part_count", 0):
            warnings.add(f"Loaded {data.part_count} numbered conversation files; final-part completeness is not verified")
        for index, record in enumerate(data):
            if not isinstance(record, dict) or not isinstance(record.get("mapping"), dict):
                raise BridgeError("Expected conversation mapping")
            cid = _string(record.get("id", record.get("conversation_id")))
            title = record.get("title", "Untitled")
            project = record.get("project_id")
            template = record.get("conversation_template_id")
            # Observed export metadata: project references use g-p-, while g-
            # custom GPT references must not be treated as project membership.
            template_project = template if isinstance(template, str) and template.startswith("g-p-") else None
            if project is not None and template_project is not None and project != template_project:
                raise BridgeError("Conflicting exported project references")
            if project is None:
                project = template_project
            if not isinstance(title, str) or (project is not None and not isinstance(project, str)):
                raise BridgeError("Invalid conversation metadata")
            sources = getattr(data, "record_sources", None)
            if sources is not None:
                part_sha, part_index, member = sources[index]
                provenance = Provenance("chatgpt-provisional", part_sha, part_index, cid, member)
            else:
                provenance = Provenance("chatgpt-provisional", artifact_sha256, index, cid)
            nodes = []
            for nid, node in sorted(record["mapping"].items()):
                _string(nid)
                if not isinstance(node, dict):
                    raise BridgeError("Invalid mapping node")
                parent = node.get("parent")
                if parent is not None:
                    _string(parent)
                raw = node.get("message")
                if raw is None:
                    nodes.append(Message(nid, parent, "structural", "", structural=True, provenance=[provenance]))
                    continue
                if not isinstance(raw, dict):
                    raise BridgeError("Invalid message")
                author = raw.get("author", {})
                content = raw.get("content", {})
                if not isinstance(author, dict) or not isinstance(content, dict):
                    raise BridgeError("Invalid message content or author")
                role = author.get("role", "unknown")
                if not isinstance(role, str):
                    raise BridgeError("Invalid message role")
                parts = content.get("parts", [])
                if not isinstance(parts, list):
                    raise BridgeError("Invalid message parts")
                if any(not isinstance(p, str) for p in parts) or content.get("content_type", "text") != "text":
                    warnings.add("Non-text content omitted; attachment bytes are not migrated")
                text = "\n".join(p for p in parts if isinstance(p, str))
                timestamp = raw.get("create_time")
                if timestamp is not None and (isinstance(timestamp, bool) or not isinstance(timestamp, (int, float)) or not math.isfinite(timestamp)):
                    raise BridgeError("Invalid message timestamp")
                nodes.append(Message(nid, parent, role, text, timestamp, provenance=[provenance]))
            conversation = Conversation(cid, title, nodes, record.get("current_node"), project, provenance=[provenance])
            conversation.created_at = _conversation_time(record.get("create_time"))
            conversation.updated_at = _conversation_time(record.get("update_time"))
            conversation.timestamp_provenance = {
                target: "chatgpt." + source + ";unix-seconds;fraction-truncated"
                for target, source in [("created_at", "create_time"), ("updated_at", "update_time")]
                if getattr(conversation, target) is not None
            }
            conversation.validate()
            conversations.append(conversation)
        if any(c.source_project_id for c in conversations):
            warnings.add("Source project links detected; project names require explicit mapping")
        return Archive(conversations), sorted(warnings)
