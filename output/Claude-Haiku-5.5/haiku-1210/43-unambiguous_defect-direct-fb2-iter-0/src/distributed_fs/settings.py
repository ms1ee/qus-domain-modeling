"""System configuration and user configuration files stored in config/."""

import copy
import os

from distributed_fs.jsonstore import read_json_file, write_json_file
from distributed_fs.paths import CONFIG_DIR, PERMISSIONS_FILE, SYSTEM_CONFIG_FILE, USERS_FILE
from distributed_fs.permissions import DEFAULT_RIGHTS

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "replicas": 2,
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
}

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}


def ensure_default_config():
    """Write default configuration files when they are missing. Existing files are kept."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.exists(USERS_FILE):
        write_json_file(USERS_FILE, DEFAULT_USERS)
    if not os.path.exists(SYSTEM_CONFIG_FILE):
        write_json_file(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.exists(PERMISSIONS_FILE):
        write_json_file(PERMISSIONS_FILE,
                        {level: list(rights) for level, rights in DEFAULT_RIGHTS.items()})


def load_system_config():
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json_file(SYSTEM_CONFIG_FILE)
    if isinstance(stored, dict):
        config.update(stored)
    return config


def load_users():
    """Return a mapping of username to password from config/users.json."""
    stored = read_json_file(USERS_FILE)
    users = {}
    if isinstance(stored, dict):
        for name, info in stored.items():
            if isinstance(info, dict) and "password" in info:
                users[name] = str(info["password"])
    return users
