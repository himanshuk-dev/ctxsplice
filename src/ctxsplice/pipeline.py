"""Deterministic, offline pipeline. Deduplicate before privacy transformations."""
from copy import deepcopy
from .models import BridgeError, Project, digest


def validate_mapping(mapping):
    if not isinstance(mapping, dict) or set(mapping) - {"projects", "conversations", "source_projects"}:
        raise BridgeError("Invalid project mapping fields")
    projects = mapping.get("projects", {})
    if not isinstance(projects, dict) or any(not isinstance(k, str) or not k or not isinstance(v, str) or not v for k, v in projects.items()):
        raise BridgeError("Projects must map IDs to names")
    for group in ("conversations", "source_projects"):
        values = mapping.get(group, {})
        if not isinstance(values, dict) or any(not isinstance(k, str) or (v is not None and (not isinstance(v, str) or v not in projects)) for k, v in values.items()):
            raise BridgeError("Mapping references an undefined project")
    return mapping


def process(archive, policy, mapping):
    mapping = validate_mapping(mapping)
    archive = deepcopy(archive)
    report = {"input_conversations": len(archive.conversations), "duplicates": 0,
              "excluded": 0, "redactions": 0, "unmapped": 0, "output_conversations": 0}
    unique = {}
    for conversation in sorted(archive.conversations, key=lambda c: (c.id, c.fingerprint())):
        if (conversation.id in policy.exclude_conversations
                or conversation.source_project_id in policy.exclude_projects):
            report["excluded"] += 1
            continue
        # Same content routed differently must not be silently merged.
        explicit = mapping.get("conversations", {})
        source = mapping.get("source_projects", {})
        target = explicit.get(conversation.id, source.get(conversation.source_project_id))
        key = (conversation.fingerprint(), target)
        if key in unique:
            existing = unique[key]
            existing.provenance.extend(p for p in conversation.provenance if p not in existing.provenance)
            by_id = {m.id: m for m in existing.messages}
            for message in conversation.messages:
                by_id[message.id].provenance.extend(p for p in message.provenance if p not in by_id[message.id].provenance)
            report["duplicates"] += 1
            continue
        conversation.id = "c-" + digest(key)
        conversation.project_id = target
        if target is None:
            report["unmapped"] += 1
        unique[key] = conversation
    archive.conversations = list(unique.values())
    for conversation in archive.conversations:
        conversation.title, count = policy.redact(conversation.title)
        report["redactions"] += count
        for message in conversation.messages:
            message.text, count = policy.redact(message.text)
            report["redactions"] += count
    archive.projects = []
    for pid, name in sorted(mapping.get("projects", {}).items()):
        name, count = policy.redact(name)
        report["redactions"] += count
        archive.projects.append(Project(pid, name))
    report["output_conversations"] = len(archive.conversations)
    report["source_projects"] = len({c.source_project_id for c in archive.conversations if c.source_project_id is not None})
    report["project_linked_conversations"] = sum(c.source_project_id is not None for c in archive.conversations)
    report["without_exported_project_link"] = sum(c.source_project_id is None for c in archive.conversations)
    return archive, report
