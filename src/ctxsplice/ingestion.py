"""Bounded JSON ingestion; ZIP members are never extracted to disk."""
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import re
import stat
from zipfile import BadZipFile, ZipFile
from .models import BridgeError

MAX_BYTES = 32 * 1024 * 1024
MAX_MEMBERS = 2000
MAX_TOTAL = 256 * 1024 * 1024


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
        raise BridgeError("JSON exceeds size limit")
    try:
        return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique_pairs, parse_float=_finite_float,
                          parse_constant=lambda _: (_ for _ in ()).throw(BridgeError("Non-finite JSON number")))
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        raise BridgeError("Invalid UTF-8 JSON") from None


def read_export(path: Path):
    if path.suffix.lower() == ".zip":
        try:
            if path.stat().st_size > MAX_TOTAL:
                raise BridgeError("ZIP exceeds size limit")
            with ZipFile(path) as archive:
                members = archive.infolist()
                if len(members) > MAX_MEMBERS or sum(m.file_size for m in members) > MAX_TOTAL:
                    raise BridgeError("ZIP exceeds member or expansion limits")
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
                    if member.file_size > MAX_BYTES or member.file_size / max(member.compress_size, 1) > 200:
                        raise BridgeError("ZIP member exceeds limits")
                    if not member.is_dir() and PurePosixPath(name).name == "conversations.json":
                        candidates.append(member)
                if len(candidates) != 1:
                    raise BridgeError("ZIP must contain exactly one conversations.json")
                with archive.open(candidates[0]) as stream:
                    raw = stream.read(MAX_BYTES + 1)
        except (BadZipFile, RuntimeError, NotImplementedError):
            raise BridgeError("Invalid or unsupported ZIP") from None
    elif path.suffix.lower() == ".json":
        with path.open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
    else:
        raise BridgeError("Input must be JSON or ZIP")
    return load_json_bytes(raw), hashlib.sha256(raw).hexdigest()
