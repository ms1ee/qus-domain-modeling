"""Configuration loading, atomic file helpers and directory layout."""
import copy
import json
import os
import re
import uuid

from distributed_fs.errors import DFSError
from distributed_fs.paths import (
    CLIENTS_DIR,
    CONFIG_DIR,
    DEFAULT_SERVERS,
    LOCKS_DIR,
    LOGS_DIR,
    PERMISSIONS_FILE,
    SERVERS_DIR,
    SYSTEM_FILE,
    TEMP_DIR,
    USERS_FILE,
)

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM = {
    "storage_servers": list(DEFAULT_SERVERS),
    "max_clients": 3,
    "cache_size": 10,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
}

_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")


def validate_file_name(file_name):
    """Ensure a file name is safe to use as a path component."""
    if not isinstance(file_name, str) or not _NAME_RE.match(file_name):
        raise DFSError(
            "Invalid file name. Use up to 100 letters, digits, '.', '_' or '-'."
        )
    return file_name


def read_json(path, default):
    """Read JSON from path, returning a copy of default on any failure."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_bytes_atomic(path, data):
    """Write bytes to a temporary file and atomically move it into place."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{uuid.uuid4().hex}.tmp"
    try:
        with open(tmp, "wb") as fh:
            fh.write(data)
        os.replace(tmp, path)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def write_json_atomic(path, data):
    """Serialize data as JSON and write it atomically."""
    payload = json.dumps(data, indent=2, sort_keys=True).encode("utf-8")
    write_bytes_atomic(path, payload)


def load_system_config():
    """Return the system configuration merged with defaults."""
    stored = read_json(SYSTEM_FILE, {})
    if not isinstance(stored, dict):
        stored = {}
    cfg = copy.deepcopy(DEFAULT_SYSTEM)
    for key in DEFAULT_SYSTEM:
        if key in stored:
            cfg[key] = stored[key]
    cfg["storage_servers"] = [str(s) for s in cfg["storage_servers"]]
    for key in ("max_clients", "cache_size", "operation_timeout", "max_file_size"):
        cfg[key] = int(cfg[key])
    return cfg


def load_users():
    """Return a mapping of username to password from config/users.json."""
    stored = read_json(USERS_FILE, {})
    users = stored.get("users") if isinstance(stored, dict) else None
    if not isinstance(users, dict) or not users:
        users = DEFAULT_USERS
    return {str(k): str(v) for k, v in users.items()}


def ensure_layout():
    """Create the required directory structure and default configuration."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR, LOCKS_DIR):
        os.makedirs(directory, exist_ok=True)
    if not os.path.isfile(SYSTEM_FILE):
        write_json_atomic(SYSTEM_FILE, DEFAULT_SYSTEM)
    if not os.path.isfile(USERS_FILE):
        write_json_atomic(USERS_FILE, {"users": DEFAULT_USERS})
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json_atomic(PERMISSIONS_FILE, {})
    servers = set(DEFAULT_SERVERS) | set(load_system_config()["storage_servers"])
    for server in sorted(servers):
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)
