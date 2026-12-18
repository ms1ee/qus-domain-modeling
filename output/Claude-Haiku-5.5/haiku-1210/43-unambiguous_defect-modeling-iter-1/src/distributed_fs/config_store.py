"""System, user and permission configuration stored in config/."""

import copy
import os

from distributed_fs.paths import (
    SERVER_NAMES,
    SYSTEM_CONFIG_FILE,
    USERS_FILE,
    PERMISSIONS_FILE,
    ensure_base_dirs,
)
from distributed_fs.utils import read_json, write_json_atomic

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(SERVER_NAMES),
    "storage_server_count": len(SERVER_NAMES),
    "max_clients": 3,
    "cache_size": 10,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}


def ensure_default_config():
    """Create directories and default configuration files when missing."""
    ensure_base_dirs()
    if not os.path.exists(SYSTEM_CONFIG_FILE):
        write_json_atomic(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.exists(USERS_FILE):
        write_json_atomic(USERS_FILE, DEFAULT_USERS)
    if not os.path.exists(PERMISSIONS_FILE):
        write_json_atomic(PERMISSIONS_FILE, {})


def load_system_config():
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    # The storage layout is fixed to two storage server directories.
    config["storage_servers"] = list(SERVER_NAMES)
    config["storage_server_count"] = len(SERVER_NAMES)
    return config


def load_users():
    users = read_json(USERS_FILE, DEFAULT_USERS)
    return users if isinstance(users, dict) else {}
