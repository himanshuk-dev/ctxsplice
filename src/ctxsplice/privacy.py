"""Configurable text redaction; this is not a comprehensive secret detector."""
from dataclasses import dataclass, field
import re
from .models import BridgeError

DEFAULT_PATTERNS = [
    r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",
    r"\bsk-[A-Za-z0-9_-]{12,}\b",
    r"(?i)\b(?:password|api[_-]?key|token)\s*[:=]\s*[^\s,;]+",
]


@dataclass
class PrivacyPolicy:
    patterns: list[str] = field(default_factory=lambda: list(DEFAULT_PATTERNS))
    exclude_conversations: list[str] = field(default_factory=list)
    exclude_projects: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict) or set(data) - {"patterns", "exclude_conversations", "exclude_projects"}:
            raise BridgeError("Unknown or invalid privacy policy fields")
        for value in data.values():
            if not isinstance(value, list) or any(not isinstance(x, str) for x in value):
                raise BridgeError("Privacy policy values must be string arrays")
        policy = cls(**data)
        try:
            for pattern in policy.patterns:
                re.compile(pattern)
        except re.error:
            raise BridgeError("Invalid privacy regular expression") from None
        return policy

    def redact(self, text):
        count = 0
        for pattern in self.patterns:
            text, matches = re.subn(pattern, "[REDACTED]", text)
            count += matches
        return text, count
