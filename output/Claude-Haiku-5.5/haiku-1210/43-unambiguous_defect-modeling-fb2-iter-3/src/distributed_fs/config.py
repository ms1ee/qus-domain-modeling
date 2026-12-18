"""System, user and permission configuration handling."""
import copy
import os

from distributed_fs.common import load_json, save_json
from distributed_fs.paths import (
    CONFIG_DIR,
    PERMISSIONS_FILE,
    STORAGE_SERVER_NAMES,
    SYSTEM_CONFIG_FILE,
    USERS_FILE,
)

VALID_PERMISSIONS = ("full", "writable", "readonly", "private")

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(STORAGE_SERVER_NAMES),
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


def ensure_default_config():
    """Create default configuration files when they are missing."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        save_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(USERS_FILE):
        save_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(PERMISSIONS_FILE):
        save_json(PERMISSIONS_FILE, {})


def load_system_config():
    """Return the system configuration merged over the defaults."""
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = load_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config


def load_users():
    """Return a mapping of username to password from the config directory."""
    users = load_json(USERS_FILE, DEFAULT_USERS)
    if not isinstance(users, dict):
        return dict(DEFAULT_USERS)
    return users
