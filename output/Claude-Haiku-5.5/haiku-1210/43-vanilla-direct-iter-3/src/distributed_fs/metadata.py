"""File index (config/permissions.json): owner, permission level, size, checksum, replicas."""
import os
import re

from distributed_fs import paths
from distributed_fs.errors import FSError
from distributed_fs.jsonstore import json_transaction, read_json

_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def validate_file_name(name):
    if not name or not _NAME_RE.match(name) or ".." in name:
        raise FSError(
            "Invalid file name. Use letters, digits, '.', '_' or '-' (max 128 characters)."
        )


def identifier(owner, file_name):
    """File identifier in the form {owner_id}_{file_name}."""
    return f"{owner}_{file_name}"


def snapshot():
    """Read the index without locking (writes are atomic replaces)."""
    data = read_json(paths.PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def transaction(timeout=30.0):
    """Locked read-modify-write access to the index."""
    return json_transaction(paths.PERMISSIONS_FILE, {}, paths.INDEX_LOCK_FILE, timeout)


def lock_path(ident):
    """Per-file lock file used for read/write/delete synchronization."""
    return os.path.join(paths.TEMP_DIR, f"lock_{ident}.lock")
