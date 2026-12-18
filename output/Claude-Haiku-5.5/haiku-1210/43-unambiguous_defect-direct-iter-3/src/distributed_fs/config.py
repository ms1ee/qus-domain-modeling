"""System and user configuration loading (config/ directory)."""

import copy
import os

from distributed_fs.paths import (
    FILE_INDEX_FILE,
    PERMISSIONS_FILE,
    SYSTEM_FILE,
    USERS_FILE,
    read_json,
    write_json,
)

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
    "max_file_size": 500 * 1024,
    "permission_levels": ["full", "writable", "readonly", "private"],
    "default_permission": "private",
}


def ensure_default_configs():
    """Create default configuration and index files when they are missing."""
    if not os.path.exists(USERS_FILE):
        write_json(USERS_FILE, copy.deepcopy(DEFAULT_USERS))
    if not os.path.exists(SYSTEM_FILE):
        write_json(SYSTEM_FILE, copy.deepcopy(DEFAULT_SYSTEM))
    if not os.path.exists(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})
    if not os.path.exists(FILE_INDEX_FILE):
        write_json(FILE_INDEX_FILE, {})


def load_users():
    """Return the user table: {username: {"password": ...}}."""
    data = read_json(USERS_FILE, copy.deepcopy(DEFAULT_USERS))
    return data if isinstance(data, dict) else {}


def load_system_config():
    """Return system parameters, merging the config file over the defaults."""
    config = copy.deepcopy(DEFAULT_SYSTEM)
    stored = read_json(SYSTEM_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config
