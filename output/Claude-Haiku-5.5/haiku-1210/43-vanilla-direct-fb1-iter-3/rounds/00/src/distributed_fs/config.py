"""Configuration files: users, system parameters and permissions."""

import copy
import json
import os

from distributed_fs.paths import CONFIG_DIR, PERMISSIONS_FILE, SYSTEM_FILE, USERS_FILE

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}

DEFAULT_SYSTEM = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 512000,
}


def read_json(path, default):
    """Read a JSON file; return a copy of default when missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    """Atomically write data as JSON to path."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    os.replace(tmp_path, path)


def ensure_config():
    """Create default configuration files if they do not exist."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.exists(USERS_FILE):
        write_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.exists(SYSTEM_FILE):
        write_json(SYSTEM_FILE, DEFAULT_SYSTEM)
    if not os.path.exists(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def load_users():
    """Return the user table {username: {"password": ...}}."""
    data = read_json(USERS_FILE, DEFAULT_USERS)
    return data if isinstance(data, dict) else {}


def load_system():
    """Return system parameters merged with defaults."""
    merged = copy.deepcopy(DEFAULT_SYSTEM)
    data = read_json(SYSTEM_FILE, {})
    if isinstance(data, dict):
        merged.update(data)
    return merged
