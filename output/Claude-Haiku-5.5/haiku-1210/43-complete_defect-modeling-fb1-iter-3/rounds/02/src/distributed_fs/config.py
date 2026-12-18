"""System configuration and user configuration files stored in config/."""
import copy
import os

from distributed_fs.common import read_json, write_json
from distributed_fs.paths import (
    CONFIG_DIR,
    PERMISSIONS_FILE,
    SERVER_NAMES,
    SYSTEM_CONFIG_FILE,
    USERS_FILE,
)

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(SERVER_NAMES),
    "max_clients": 3,
    "cache_size": 10,            # cache capacity limit, in number of files
    "operation_timeout": 30,     # seconds
    "max_file_size": 500 * 1024  # bytes
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}


def ensure_config_files():
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(USERS_FILE):
        write_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def load_system_config():
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    if isinstance(stored, dict):
        config.update(stored)
    return config


def load_users():
    """Return a mapping of username to password."""
    users = read_json(USERS_FILE, DEFAULT_USERS)
    if not isinstance(users, dict):
        return dict(DEFAULT_USERS)
    return {str(name): str(password) for name, password in users.items()}
