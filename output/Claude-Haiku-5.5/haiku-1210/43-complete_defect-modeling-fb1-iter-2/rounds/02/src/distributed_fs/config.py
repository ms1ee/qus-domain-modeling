"""System and user configuration loading (config/ directory)."""
import copy

from distributed_fs.jsonio import read_json, write_json
from distributed_fs.paths import SERVER_NAMES, SYSTEM_CONFIG_FILE, USERS_FILE

DEFAULT_USERS = {
    "users": [
        {"username": "user1", "password": "password123"},
        {"username": "user2", "password": "password234"},
        {"username": "user3", "password": "password345"},
    ]
}

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(SERVER_NAMES),
    "replica_count": 2,
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 512000,
}


def load_system_config():
    """Load system parameters, creating the default configuration if needed."""
    stored = read_json(SYSTEM_CONFIG_FILE)
    if not isinstance(stored, dict):
        stored = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
        write_json(SYSTEM_CONFIG_FILE, stored)
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    config.update(stored)
    return config


def load_users():
    """Load the user table as a mapping of username -> password."""
    stored = read_json(USERS_FILE)
    if not isinstance(stored, dict) or not isinstance(stored.get("users"), list):
        stored = copy.deepcopy(DEFAULT_USERS)
        write_json(USERS_FILE, stored)
    users = {}
    for item in stored["users"]:
        if isinstance(item, dict) and "username" in item and "password" in item:
            users[str(item["username"])] = str(item["password"])
    return users
