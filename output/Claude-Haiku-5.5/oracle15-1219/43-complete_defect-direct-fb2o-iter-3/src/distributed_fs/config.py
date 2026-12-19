"""Loading of configuration files stored in config/."""

import copy

from distributed_fs import fsutil, paths

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(paths.SERVER_NAMES),
    "replica_count": 2,
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
    "disk_limit_mb": 100,
}

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}


def load_system_config():
    """Return the system configuration, creating the file if missing."""
    stored = fsutil.read_json(paths.SYSTEM_CONFIG_FILE, None)
    if not isinstance(stored, dict):
        stored = {}
        fsutil.write_json(paths.SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    config.update(stored)
    return config


def load_users():
    """Return the user table (username -> {"password": ...})."""
    stored = fsutil.read_json(paths.USERS_CONFIG_FILE, None)
    if not isinstance(stored, dict) or not stored:
        stored = copy.deepcopy(DEFAULT_USERS)
        fsutil.write_json(paths.USERS_CONFIG_FILE, stored)
    return stored
