"""Configuration files and JSON helpers."""

import copy
import json
import os

from distributed_fs import paths

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(paths.SERVER_NAMES),
    "replication_factor": 2,
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}


def load_json(path, default):
    """Load a JSON file; return a copy of ``default`` if missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def save_json(path, data):
    """Atomically write ``data`` as JSON to ``path``."""
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    os.replace(tmp_path, path)


def ensure_config_files():
    """Create default configuration files when they are missing."""
    os.makedirs(paths.CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(paths.SYSTEM_CONFIG_FILE):
        save_json(paths.SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(paths.USERS_FILE):
        save_json(paths.USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(paths.PERMISSIONS_FILE):
        save_json(paths.PERMISSIONS_FILE, {})


def load_system_config():
    """Return the system configuration merged with defaults."""
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = load_json(paths.SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config


def load_users():
    """Return a mapping of username to password."""
    users = load_json(paths.USERS_FILE, DEFAULT_USERS)
    if not isinstance(users, dict):
        return copy.deepcopy(DEFAULT_USERS)
    return users
