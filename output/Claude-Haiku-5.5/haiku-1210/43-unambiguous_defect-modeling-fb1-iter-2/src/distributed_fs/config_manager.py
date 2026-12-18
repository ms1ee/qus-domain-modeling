"""System and user configuration stored in config/."""

import copy
import os

from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import (
    CONFIG_DIR,
    PERMISSIONS_FILE,
    SYSTEM_CONFIG_FILE,
    USERS_FILE,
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
    "max_file_size": 500 * 1024,
}


def ensure_config_files():
    """Create default configuration files when they are missing."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(USERS_FILE):
        write_json(USERS_FILE, {name: {"password": pwd} for name, pwd in DEFAULT_USERS.items()})
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def load_system_config():
    """Return the system configuration merged over the defaults."""
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config


def authenticate(username, password):
    """Check username/password against config/users.json."""
    users = read_json(USERS_FILE, {})
    if not isinstance(users, dict):
        return False
    entry = users.get(username)
    return isinstance(entry, dict) and entry.get("password") == password
