"""Shared helper functions: validation, hashing, atomic file I/O."""
import hashlib
import json
import os
import re
import uuid
from pathlib import Path

from distributed_fs.errors import FSError

_FILE_NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")


def validate_file_name(name):
    """Ensure a file name is safe (no path separators or special names)."""
    if not isinstance(name, str) or not _FILE_NAME_RE.match(name) or name in (".", ".."):
        raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-' only.")
    return name


def make_file_id(owner, name):
    """Unique file identifier in the form {owner_id}_{file_name}."""
    return f"{owner}_{name}"


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def atomic_write_bytes(path, data):
    """Write bytes to a temporary file and atomically move it into place."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp")
    with open(tmp, "wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)


def atomic_write_json(path, obj):
    atomic_write_bytes(path, json.dumps(obj, indent=2, sort_keys=True).encode("utf-8"))


def read_json(path, default):
    """Read a JSON document; return ``default`` if missing or malformed."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        return default
    except (json.JSONDecodeError, UnicodeDecodeError):
        return default
