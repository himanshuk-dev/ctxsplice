"""Bounded JSON ingestion; ZIP members are never extracted to disk."""
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import re
import stat
from zipfile import BadZipFile, ZipFile
from .models import BridgeError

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
                candidates = []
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
                    if not member.is_dir() and PurePosixPath(name).name == "conversations.json":
                        candidates.append(member)
                if len(candidates) != 1:
                    raise BridgeError("ZIP must contain exactly one conversations.json")
                selected = candidates[0]
                if selected.file_size > MAX_BYTES:
                    raise BridgeError("conversations.json exceeds the 256 MiB JSON limit")
                if selected.file_size / max(selected.compress_size, 1) > 200:
                    raise BridgeError("Selected JSON exceeds compression ratio limit")
                # Attachments are not opened or expanded; their sizes do not count
                # toward the JSON budget. ZipFile seeks directly to this member.
                with archive.open(selected) as stream:
                    raw = stream.read(MAX_BYTES + 1)
        except (BadZipFile, RuntimeError, NotImplementedError):
            raise BridgeError("Invalid or unsupported ZIP") from None
    elif path.suffix.lower() == ".json":
        with path.open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
    else:
        raise BridgeError("Input must be JSON or ZIP")
    return load_json_bytes(raw), hashlib.sha256(raw).hexdigest()
