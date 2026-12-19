"""System and user configuration."""
import copy
import os

from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import (
    FILE_INDEX_FILE,
    PERMISSIONS_FILE,
    SERVER_NAMES,
    SYSTEM_FILE,
    USERS_FILE,
)

DEFAULT_SYSTEM = {
    "storage_servers": list(SERVER_NAMES),
    "replication_factor": 2,
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
    "lock_wait_timeout": 5,
    "permission_levels": ["full", "writable", "readonly", "private"],
}

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}


def ensure_default_configs():
    """Create default configuration files that are missing."""
    defaults = (
        (SYSTEM_FILE, DEFAULT_SYSTEM),
        (USERS_FILE, DEFAULT_USERS),
        (PERMISSIONS_FILE, {}),
        (FILE_INDEX_FILE, {}),
    )
    for path, default in defaults:
        if not os.path.exists(path):
            write_json(path, default)


def load_system_config():
    """Return the merged system configuration."""
    config = copy.deepcopy(DEFAULT_SYSTEM)
    config.update(read_json(SYSTEM_FILE, {}))
    config["storage_servers"] = list(SERVER_NAMES)
    return config


def operation_timeout():
    """Operation timeout in seconds (used for lock staleness)."""
    return float(load_system_config()["operation_timeout"])


def load_users():
    """Return the user table: {username: {"password": ...}}."""
    return read_json(USERS_FILE, DEFAULT_USERS)
