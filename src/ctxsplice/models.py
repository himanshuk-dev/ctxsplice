"""Canonical v1 graph. IDs are opaque; parent links preserve structural nodes."""
from dataclasses import asdict, dataclass, field
import hashlib
import json


class BridgeError(ValueError):
    """A safe-to-display validation error; never include source content."""


def stable_json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(stable_json(value).encode()).hexdigest()


@dataclass(frozen=True)
class Provenance:
    adapter: str
    artifact_sha256: str
    record_index: int
    source_id: str
    source_member: str | None = None


@dataclass
class Message:
    id: str
    parent_id: str | None
    role: str
    text: str
    created_at: float | None = None
    structural: bool = False
    provenance: list[Provenance] = field(default_factory=list)


@dataclass
class Project:
    id: str
    name: str
    provenance: str = "explicit-mapping"


@dataclass
class Conversation:
    id: str
    title: str
    messages: list[Message]
    current_node: str | None
    source_project_id: str | None = None
    project_id: str | None = None
    provenance: list[Provenance] = field(default_factory=list)

    # Optional v1 extension: absent values retain the legacy payload contract.
    created_at: int | None = None
    updated_at: int | None = None
    timestamp_provenance: dict[str, str] = field(default_factory=dict)

    def validate(self):
        for value in (self.created_at, self.updated_at):
            if value is not None and (type(value) is not int or value <= 0 or value > 2**63 - 1):
                raise BridgeError("Invalid conversation timestamp")
        nodes = {m.id: m for m in self.messages}
        if len(nodes) != len(self.messages):
            raise BridgeError("Duplicate node IDs")
        if self.current_node is not None and self.current_node not in nodes:
            raise BridgeError("Unknown current node")
        done = set()
        for node in self.messages:
            path = set()
            cursor = node.id
            while cursor is not None and cursor not in done:
                if cursor not in nodes:
                    raise BridgeError("Dangling parent link")
                if cursor in path:
                    raise BridgeError("Cyclic conversation graph")
                path.add(cursor)
                cursor = nodes[cursor].parent_id
            done.update(path)

    def fingerprint(self):
        # Conservative deduplication: graph identity, text, message timestamps and source
        # project must all agree. Titles and provenance do not define identity.
        return digest({"nodes": [
            {k: v for k, v in asdict(m).items() if k != "provenance"}
            for m in sorted(self.messages, key=lambda m: m.id)
        ], "current": self.current_node, "project": self.source_project_id})


@dataclass
class Archive:
    conversations: list[Conversation]
    projects: list[Project] = field(default_factory=list)
    schema_version: int = 1

    def to_dict(self):
        return asdict(self)
