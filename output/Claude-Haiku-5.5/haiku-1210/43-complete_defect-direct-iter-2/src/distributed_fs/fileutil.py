"""Small helpers for JSON/text persistence, checksums and name validation."""
import hashlib
import json
import os
import re
import uuid

from distributed_fs.errors import FSError

MAX_NAME_LENGTH = 128
_NAME_RE = re.compile(r"^[A-Za-z0-9._\-]+$")


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_json(path, default):
    """Read JSON from ``path``; return ``default`` (of the same type) on any problem."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return default
    return data if isinstance(data, type(default)) else default


def atomic_write_text(path, text):
    """Write text atomically (temp file + os.replace) so readers never see partial data."""
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    tmp = os.path.join(
        directory,
        f".{os.path.basename(path)}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp",
    )
    with open(tmp, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)
    os.replace(tmp, path)


def write_json_atomic(path, data):
    atomic_write_text(path, json.dumps(data, indent=2, sort_keys=True))


def read_text(path):
    with open(path, "r", encoding="utf-8", newline="") as handle:
        return handle.read()


def validate_name(name):
    if (not name or len(name) > MAX_NAME_LENGTH or name.startswith(".")
            or not _NAME_RE.match(name)):
        raise FSError(
            "Invalid file name. Use letters, digits, '.', '_' or '-' "
            "(max 128 characters, not starting with '.')."
        )
