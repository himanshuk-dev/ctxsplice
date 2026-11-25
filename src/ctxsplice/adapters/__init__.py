"""Adapter contracts keep platform schemas outside the processing engine."""
from typing import Protocol
from ..models import Archive


class SourceAdapter(Protocol):
    def parse(self, data: object, artifact_sha256: str) -> tuple[Archive, list[str]]: ...


class DestinationAdapter(Protocol):
    def render(self, archive: Archive) -> dict[str, str]: ...
