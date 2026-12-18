"""System and user configuration files stored in config/."""

import copy
import os

from distributed_fs.jsonio import read_json, write_json
from distributed_fs.paths import SYSTEM_CONFIG_FILE, USERS_FILE

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 60,
    "replica_count": 2,
    "max_file_size": 500 * 1024,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}


def ensure_default_configs():
    """Create default configuration files when they are missing."""
    if not os.path.exists(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.exists(USERS_FILE):
        write_json(USERS_FILE, DEFAULT_USERS)


def load_system_config():
    """Return the system configuration merged with defaults."""
    ensure_default_configs()
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config


def load_users():
    """Return a mapping of username to password."""
    ensure_default_configs()
    users = read_json(USERS_FILE, {})
    if not isinstance(users, dict) or not users:
        return dict(DEFAULT_USERS)
    return {str(name): str(password) for name, password in users.items()}
