"""Shared helpers: errors, validation, JSON and atomic file helpers."""
import hashlib
import json
import os
import re
import uuid
from datetime import datetime

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")

_NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")


class FSError(Exception):
    """User-facing error. Its message is shown directly to the user."""


def now_iso():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def validate_name(name):
    if (not name or not _NAME_RE.match(name) or name.startswith(".")
            or name.endswith((".meta", ".tmp"))):
        raise FSError("Invalid file name. Use 1-128 letters, digits, '.', '_' or '-'.")
    return name


def file_id_for(owner, name):
    """File identifier in the {owner_id}_{file_name} format."""
    return f"{owner}_{name}"


def client_id_for_pid(pid):
    return f"client_{pid}"


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def read_bytes(path):
    try:
        with open(path, "rb") as fh:
            return fh.read()
    except OSError:
        return None


def read_json(path, default=None):
    raw = read_bytes(path)
    if raw is None:
        return default
    try:
        return json.loads(raw.decode("utf-8"))
    except ValueError:
        return default


def atomic_write_bytes(path, data):
    """Write through a temporary file and atomically replace the target."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp = f"{path}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, path)


def write_json(path, obj):
    atomic_write_bytes(path, (json.dumps(obj, indent=2, sort_keys=True) + "\n").encode("utf-8"))
