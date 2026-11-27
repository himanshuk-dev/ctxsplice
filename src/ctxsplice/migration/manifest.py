"""Private atomic checkpoints. A manifest contains identifiers/hashes, never text or tokens."""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile

from ..models import BridgeError, digest
from ..ingestion import load_json_bytes


def now():
    return datetime.now(timezone.utc).isoformat()


def new_manifest(identity, source_fingerprint):
    return {'schema_version': 1, 'source_platform': 'chatgpt', 'destination_identity': identity,
            'source_export_fingerprints': [source_fingerprint], 'folders': {}, 'conversations': {},
            'created_at': now(), 'updated_at': now()}


def validate_manifest(data, identity):
    if (not isinstance(data, dict) or type(data.get('schema_version')) is not int or data.get('schema_version') != 1
            or data.get('destination_identity') != identity
            or not isinstance(data.get('folders'), dict) or not isinstance(data.get('conversations'), dict)
            or not isinstance(data.get('source_export_fingerprints'), list)):
        raise BridgeError('Manifest schema or destination/account identity does not match')
    for records in (data['folders'], data['conversations']):
        if any(not isinstance(k, str) or not isinstance(v, dict) for k, v in records.items()):
            raise BridgeError('Invalid migration manifest records')
    return data


def revision(data):
    return digest(data)


class ManifestStore:
    def __init__(self, path):
        self.path = Path(path)

    def load(self, identity, source_fingerprint):
        if self.path.is_symlink():
            raise BridgeError('Manifest must not be a symbolic link')
        if not self.path.exists():
            return new_manifest(identity, source_fingerprint)
        if self.path.stat().st_mode & 0o077:
            raise BridgeError('Manifest permissions must be private (0600)')
        try:
            with self.path.open('rb') as stream:
                raw = stream.read(16 * 1024 * 1024 + 1)
            if len(raw) > 16 * 1024 * 1024:
                raise ValueError()
            return validate_manifest(load_json_bytes(raw), identity)
        except BridgeError:
            raise
        except (ValueError, UnicodeError, RecursionError):
            raise BridgeError('Invalid migration manifest') from None

    def save(self, data):
        if self.path.is_symlink():
            raise BridgeError('Manifest must not be a symbolic link')
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        data['updated_at'] = now()
        encoded = json.dumps(data, sort_keys=True, allow_nan=False) + '\n'
        if len(encoded.encode('utf-8')) > 16 * 1024 * 1024:
            raise BridgeError('Migration manifest exceeds the 16 MiB state limit; use smaller tracked groups')
        fd, temporary = tempfile.mkstemp(prefix='.ctxsplice-state-', dir=self.path.parent)
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as stream:
                stream.write(encoded)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
            if os.name != 'nt':
                directory = os.open(self.path.parent, os.O_RDONLY)
                try:
                    os.fsync(directory)
                finally:
                    os.close(directory)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    @contextmanager
    def locked(self):
        # Exclusive sidecar creation is portable. A crash leaves a stale lock;
        # manual removal is allowed only after confirming no executor is active.
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        lock = self.path.with_name(self.path.name + '.lock')
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            raise BridgeError('Migration state is locked; ensure no executor is active before clearing a stale lock') from None
        try:
            os.close(fd)
            yield
        finally:
            lock.unlink()
