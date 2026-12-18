"""System configuration and user configuration storage."""

import copy
import os

from distributed_fs.json_store import read_json, write_json
from distributed_fs.paths import (
    PERMISSIONS_FILE,
    SYSTEM_CONFIG_FILE,
    USERS_FILE,
    ensure_directories,
)

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "replication_factor": 2,
    "max_file_size_bytes": 500 * 1024,
}


def ensure_default_config():
    """Create the directory structure and default configuration files if missing."""
    ensure_directories(DEFAULT_SYSTEM_CONFIG["storage_servers"])
    if not os.path.isfile(USERS_FILE):
        write_json(USERS_FILE, {"users": DEFAULT_USERS})
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {"permissions": {}})


def load_users():
    """Return a mapping of username to password from the user configuration."""
    data = read_json(USERS_FILE, {"users": DEFAULT_USERS})
    users = data.get("users", {}) if isinstance(data, dict) else {}
    if not isinstance(users, dict):
        users = {}
    return {str(name): str(password) for name, password in users.items()}


def load_system_config():
    """Return the system configuration merged over the defaults."""
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    if isinstance(stored, dict):
        config.update(stored)
    return config
