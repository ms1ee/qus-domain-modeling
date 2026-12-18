"""Configuration loading, default configuration and atomic JSON helpers."""
import copy
import json
import os
import time

from distributed_fs.paths import CONFIG_DIR, PERMISSIONS_FILE, SYSTEM_FILE, USERS_FILE

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout_threshold": 30,
}


def read_json(path, default):
    """Read a JSON file; return a copy of default if missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json_atomic(path, data):
    """Write JSON data to a temporary file and atomically replace the target."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
        handle.flush()
        os.fsync(handle.fileno())
    for _ in range(10):
        try:
            os.replace(tmp_path, path)
            return
        except PermissionError:
            time.sleep(0.05)
    os.replace(tmp_path, path)


def ensure_config():
    """Create default configuration files when they are missing."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(USERS_FILE):
        write_json_atomic(USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(SYSTEM_FILE):
        write_json_atomic(SYSTEM_FILE, DEFAULT_SYSTEM)
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json_atomic(PERMISSIONS_FILE, {})


def load_users():
    """Return a mapping of username to password."""
    data = read_json(USERS_FILE, DEFAULT_USERS)
    return data if isinstance(data, dict) else dict(DEFAULT_USERS)


def load_system():
    """Return the system configuration merged with defaults."""
    merged = dict(DEFAULT_SYSTEM)
    data = read_json(SYSTEM_FILE, {})
    if isinstance(data, dict):
        merged.update(data)
    return merged


def load_permissions():
    """Return the mapping of file identifier to permission level."""
    data = read_json(PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}
