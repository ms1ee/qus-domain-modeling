"""System and user configuration stored in the config/ directory."""
import copy
import os

from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import (
    CONFIG_DIR,
    PERMISSIONS_FILE,
    SERVER_NAMES,
    SYSTEM_CONFIG_FILE,
    USERS_FILE,
)

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(SERVER_NAMES),
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
}


def ensure_default_configs():
    """Create default configuration files when they are missing. Existing files are kept."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(USERS_FILE):
        write_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, copy.deepcopy(DEFAULT_SYSTEM_CONFIG))
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def load_users():
    """Return a mapping of username -> password."""
    data = read_json(USERS_FILE, {})
    return data if isinstance(data, dict) else {}


def load_system_config():
    """Return system parameters, falling back to defaults for missing keys."""
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    data = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(data, dict):
        config.update(data)
    return config
