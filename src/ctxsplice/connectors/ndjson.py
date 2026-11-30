"""Bounded UTF-8 NDJSON records. Only byte LF is a record delimiter."""
from ..ingestion import load_json_bytes
from ..models import BridgeError
from .openwebui import ConnectorError


def iter_records(stream, stats, *, max_bytes=512 * 1024 * 1024,
                 max_record_bytes=32 * 1024 * 1024, max_records=100000,
                 chunk_bytes=64 * 1024):
    stats.update(bytes=0, records=0)
    pending = bytearray()

    def decode(raw):
        try:
            record = load_json_bytes(raw)
        except (BridgeError, ValueError, UnicodeError, RecursionError):
            raise ConnectorError('response', 'Destination export contains invalid UTF-8 or JSON') from None
        if not isinstance(record, dict):
            raise ConnectorError('response', 'Destination export requires NDJSON objects')
        stats['records'] += 1
        if stats['records'] > max_records:
            raise ConnectorError('response', 'Destination export exceeds the record count limit')
        return record

    while True:
        chunk = stream.read(chunk_bytes)
        if not chunk:
            break
        stats['bytes'] += len(chunk)
        if stats['bytes'] > max_bytes:
            raise ConnectorError('response', 'Destination export exceeds the streaming byte limit')
        pending.extend(chunk)
        start = 0
        while True:
            end = pending.find(b'\n', start)
            if end < 0:
                break
            if end - start > max_record_bytes:
                raise ConnectorError('response', 'Destination export exceeds the per-record byte limit')
            raw = bytes(pending[start:end])
            start = end + 1
            if raw.strip():
                yield decode(raw)
        if start:
            del pending[:start]
        if len(pending) > max_record_bytes:
            raise ConnectorError('response', 'Destination export exceeds the per-record byte limit')
    if pending.strip():
        yield decode(bytes(pending))
