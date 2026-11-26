"""Bounded JSON ingestion; ZIP members are never extracted to disk."""
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import re
import stat
from zipfile import BadZipFile, ZipFile
from .models import BridgeError, digest

MAX_BYTES = 256 * 1024 * 1024  # Selected JSON payload, not attachment bytes.
MAX_MEMBERS = 100_000
MAX_ZIP_BYTES = 8 * 1024 * 1024 * 1024


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise BridgeError("Duplicate JSON object key")
        result[key] = value
    return result


def _finite_float(value):
    number = float(value)
    if not math.isfinite(number):
        raise BridgeError("Non-finite JSON number")
    return number


def load_json_bytes(raw):
    if len(raw) > MAX_BYTES:
        raise BridgeError("JSON exceeds the 256 MiB payload limit")
    try:
        return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique_pairs, parse_float=_finite_float,
                          parse_constant=lambda _: (_ for _ in ()).throw(BridgeError("Non-finite JSON number")))
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        raise BridgeError("Invalid UTF-8 JSON") from None


class ExportRecords(list):
    """Conversation arrays with per-record input provenance for split exports."""

    def __init__(self):
        super().__init__()
        self.record_sources = []
        self.part_count = 0


def _select_conversations(members):
    single = []
    numbered = []
    for member in members:
        if member.is_dir():
            continue
        path = PurePosixPath(member.filename)
        if path.name == "conversations.json":
            single.append(member)
        match = re.fullmatch(r"conversations-(\d{3,})\.json", path.name)
        if match:
            numbered.append((int(match[1]), member))
    if single:
        if len(single) != 1 or numbered:
            raise BridgeError("ZIP has ambiguous conversation files; use one complete export")
        return single, False
    if not numbered:
        raise BridgeError("ZIP needs conversations.json or numbered conversations-000.json parts")
    if len({PurePosixPath(m.filename).parent for _, m in numbered}) != 1:
        raise BridgeError("Numbered conversation files must share one directory")
    numbered.sort(key=lambda pair: pair[0])
    if [number for number, _ in numbered] != list(range(len(numbered))):
        raise BridgeError("Numbered conversation files must start at 000 without gaps or duplicate numbers")
    return [member for _, member in numbered], True


def read_export(path: Path):
    if path.suffix.lower() == ".zip":
        try:
            if path.stat().st_size > MAX_ZIP_BYTES:
                raise BridgeError("ZIP exceeds the 8 GiB archive limit")
            with ZipFile(path) as archive:
                members = archive.infolist()
                if len(members) > MAX_MEMBERS:
                    raise BridgeError("ZIP exceeds member count limit")
                names = set()
                for member in members:
                    name = member.filename
                    parts = PurePosixPath(name).parts
                    mode = member.external_attr >> 16
                    if (name.startswith("/") or ".." in parts or "\\" in name
                            or re.match(r"^[A-Za-z]:", name) or stat.S_ISLNK(mode)):
                        raise BridgeError("Unsafe ZIP member")
                    if name in names:
                        raise BridgeError("Duplicate ZIP member")
                    names.add(name)
                    if member.flag_bits & 1:
                        raise BridgeError("Encrypted ZIP unsupported")
                selected, split = _select_conversations(members)
                if sum(member.file_size for member in selected) > MAX_BYTES:
                    raise BridgeError("Conversation JSON payloads exceed the combined 256 MiB JSON limit")
                records = ExportRecords()
                parts = []
                total_read = 0
                for member in selected:
                    if member.file_size / max(member.compress_size, 1) > 200:
                        raise BridgeError("Selected JSON exceeds compression ratio limit")
                    # Skip attachment bytes entirely and read one bounded part at a time.
                    with archive.open(member) as stream:
                        raw = stream.read(MAX_BYTES - total_read + 1)
                    total_read += len(raw)
                    if total_read > MAX_BYTES:
                        raise BridgeError("Conversation JSON payloads exceed the combined 256 MiB JSON limit")
                    data = load_json_bytes(raw)
                    sha = hashlib.sha256(raw).hexdigest()
                    if not split:
                        return data, sha
                    if not isinstance(data, list):
                        raise BridgeError("Each numbered conversation file must contain an array")
                    records.extend(data)
                    records.record_sources.extend((sha, index, member.filename) for index in range(len(data)))
                    parts.append([member.filename, sha])
                records.part_count = len(selected)
                return records, digest(parts)
        except (BadZipFile, RuntimeError, NotImplementedError):
            raise BridgeError("Invalid or unsupported ZIP") from None
    elif path.suffix.lower() == ".json":
        with path.open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
    else:
        raise BridgeError("Input must be JSON or ZIP")
    return load_json_bytes(raw), hashlib.sha256(raw).hexdigest()
