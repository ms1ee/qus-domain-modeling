"""System, user and permission configuration helpers (JSON files in config/)."""
import copy
import json
import os
import uuid

from distributed_fs.paths import (
    PERMISSIONS_FILE,
    SYSTEM_CONFIG_FILE,
    USERS_FILE,
    ensure_layout,
)

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
DEFAULT_PERMISSION = "private"

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 512000,
    "replica_count": 2,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}


def read_json(path, default):
    """Read a JSON file; return a copy of default if missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json_atomic(path, data):
    """Write JSON to a temporary file and atomically replace the target."""
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    tmp_path = os.path.join(
        directory, f".{os.path.basename(path)}.{os.getpid()}.{uuid.uuid4().hex}.tmp")
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    os.replace(tmp_path, path)


def ensure_config_files():
    """Create the directory layout and default configuration files if missing."""
    ensure_layout()
    if not os.path.exists(SYSTEM_CONFIG_FILE):
        write_json_atomic(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.exists(USERS_FILE):
        write_json_atomic(USERS_FILE, {
            "users": {name: {"password": pw} for name, pw in DEFAULT_USERS.items()}
        })
    if not os.path.exists(PERMISSIONS_FILE):
        write_json_atomic(PERMISSIONS_FILE, {})


def load_system_config():
    """Return the system configuration merged over the defaults."""
    ensure_config_files()
    data = read_json(SYSTEM_CONFIG_FILE, {})
    merged = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    if isinstance(data, dict):
        merged.update(data)
    return merged


def load_users():
    """Return a mapping of username to password from config/users.json."""
    ensure_config_files()
    data = read_json(USERS_FILE, {})
    raw = data.get("users", {}) if isinstance(data, dict) else {}
    users = {}
    if isinstance(raw, dict):
        for name, info in raw.items():
            password = info.get("password") if isinstance(info, dict) else info
            if password is not None:
                users[str(name)] = str(password)
    return users
