"""Configuration file handling (config/ directory) and atomic JSON helpers."""

import copy
import json
import os
import uuid

from . import paths

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(paths.SERVER_NAMES),
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 60,
    "replica_count": 2,
    "max_file_size": 500 * 1024,
}

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}


def read_json(path, default):
    """Read JSON from path, returning a copy of default if missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    """Write JSON atomically (write temp file, then replace)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    os.replace(tmp_path, path)


def ensure_config_files():
    """Create default configuration files when they are missing."""
    os.makedirs(paths.CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(paths.USERS_FILE):
        write_json(paths.USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(paths.SYSTEM_FILE):
        write_json(paths.SYSTEM_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(paths.PERMISSIONS_FILE):
        write_json(paths.PERMISSIONS_FILE, {})
    if not os.path.isfile(paths.METADATA_FILE):
        write_json(paths.METADATA_FILE, {})


def load_system_config():
    """Return system configuration merged over the defaults."""
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    loaded = read_json(paths.SYSTEM_FILE, {})
    if isinstance(loaded, dict):
        config.update(loaded)
    return config


def load_users():
    """Return the user table: {username: {"password": ...}}."""
    data = read_json(paths.USERS_FILE, DEFAULT_USERS)
    return data if isinstance(data, dict) else copy.deepcopy(DEFAULT_USERS)
