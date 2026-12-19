"""System and user configuration stored in the config/ directory."""
import copy

from distributed_fs.jsonstore import read_json, write_json_atomic
from distributed_fs.paths import SYSTEM_FILE, USERS_FILE

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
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


def load_system_config():
    """Return the system configuration, creating the default file if needed."""
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_FILE, None)
    if stored is None:
        write_json_atomic(SYSTEM_FILE, config)
    elif isinstance(stored, dict):
        config.update(stored)
    return config


def load_users():
    """Return the user table, creating the default file if needed."""
    users = copy.deepcopy(DEFAULT_USERS)
    stored = read_json(USERS_FILE, None)
    if stored is None:
        write_json_atomic(USERS_FILE, users)
    elif isinstance(stored, dict):
        users = stored
    return users
