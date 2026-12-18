"""File metadata, permission levels and access checks (config/permissions.json)."""
import os
import re
import threading

from distributed_fs.errors import DFSError
from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import CONFIG_DIR

PERMISSIONS_PATH = os.path.join(CONFIG_DIR, "permissions.json")

PERMISSION_ALIASES = {
    "full": "full",
    "shared": "full",
    "writable": "writable",
    "readonly": "readonly",
    "private": "private",
}

ACCESS_RIGHTS = {
    "full": {"read", "write", "delete"},
    "writable": {"read", "write"},
    "readonly": {"read"},
    "private": set(),  # only the owner may access
}

MAX_NAME_LENGTH = 128
_INVALID_CHARS = set('/\\:*?"<>|')


def normalize_permission(value):
    key = (value or "").strip().lower()
    if key not in PERMISSION_ALIASES:
        raise DFSError("Invalid permission. Use writable, readonly, or private.")
    return PERMISSION_ALIASES[key]


def validate_file_name(name):
    if not name or len(name) > MAX_NAME_LENGTH or name in (".", ".."):
        raise DFSError("Invalid file name.")
    if name.startswith(".") or any(c in _INVALID_CHARS or ord(c) < 32 for c in name):
        raise DFSError("Invalid file name.")


def make_identifier(owner_id, file_name):
    """File identifier format: {owner_id}_{file_name}."""
    return f"{owner_id}_{file_name}"


def check_access(record, username, operation):
    """Return True if username may perform operation ('read', 'write', 'delete')."""
    if record.get("owner") == username:
        return True
    rights = ACCESS_RIGHTS.get(record.get("permission"), set())
    return operation in rights


class MetadataStore:
    def __init__(self, path=PERMISSIONS_PATH):
        self.path = path
        self._lock = threading.RLock()

    def _load(self):
        data = read_json(self.path, {"files": {}})
        if not isinstance(data, dict) or not isinstance(data.get("files"), dict):
            data = {"files": {}}
        return data

    def all(self):
        with self._lock:
            return {k: dict(v) for k, v in self._load()["files"].items()}

    def get(self, identifier):
        with self._lock:
            record = self._load()["files"].get(identifier)
            return dict(record) if record is not None else None

    def put(self, identifier, record):
        with self._lock:
            data = self._load()
            data["files"][identifier] = dict(record)
            write_json(self.path, data)

    def update(self, identifier, **fields):
        with self._lock:
            data = self._load()
            record = data["files"].get(identifier)
            if record is None:
                return
            record.update(fields)
            write_json(self.path, data)

    def remove(self, identifier):
        with self._lock:
            data = self._load()
            data["files"].pop(identifier, None)
            write_json(self.path, data)

    def resolve(self, username, file_name):
        """Find a file: the current user's own file first, else another owner's."""
        with self._lock:
            files = self._load()["files"]
        own = make_identifier(username, file_name)
        if own in files:
            return own, dict(files[own])
        for identifier in sorted(files):
            record = files[identifier]
            if record.get("file_name") == file_name:
                return identifier, dict(record)
        return None, None

    def reset(self):
        with self._lock:
            write_json(self.path, {"files": {}})
