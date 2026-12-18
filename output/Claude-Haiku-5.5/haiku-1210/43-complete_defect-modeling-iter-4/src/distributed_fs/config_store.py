"""Configuration files, JSON persistence helpers and default settings."""
import copy
import json
import os
import uuid

from .paths import CONFIG_DIR, PERMISSIONS_FILE, SYSTEM_CONFIG_FILE, USERS_FILE

VALID_PERMISSIONS = ("full", "writable", "readonly", "private")

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "storage_server_count": 2,
    "replica_count": 2,
    "max_client_count": 3,
    "cache_capacity_limit": 10,
    "operation_timeout_seconds": 30,
    "max_file_size_bytes": 500 * 1024,
}


def read_json(path, default):
    """Read a JSON file; return a copy of default if missing or invalid."""
    if not os.path.exists(path):
        return copy.deepcopy(default)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    """Atomically write JSON data to a file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{uuid.uuid4().hex}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    os.replace(tmp_path, path)


def ensure_config_files():
    """Create default configuration files if they do not exist yet."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.exists(USERS_FILE):
        write_json(USERS_FILE, {"users": DEFAULT_USERS})
    if not os.path.exists(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.exists(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def load_system_config():
    """Return the system configuration merged with defaults."""
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config


def load_users():
    """Return a mapping of username -> password from the user configuration."""
    data = read_json(USERS_FILE, {"users": DEFAULT_USERS})
    users = data.get("users", {}) if isinstance(data, dict) else {}
    return users if isinstance(users, dict) else {}
