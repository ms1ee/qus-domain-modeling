"""System configuration and user configuration."""

import copy
import os

from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import SYSTEM_CONFIG_FILE, USERS_FILE

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "replica_count": 2,
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 512 * 1024,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}


def ensure_config_files():
    """Create default configuration files if they do not exist."""
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(USERS_FILE):
        write_json(USERS_FILE, DEFAULT_USERS)


def load_system_config():
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config


def load_users():
    users = read_json(USERS_FILE, DEFAULT_USERS)
    if not isinstance(users, dict):
        return dict(DEFAULT_USERS)
    return {str(name): str(password) for name, password in users.items()}
