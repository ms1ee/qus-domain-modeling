"""Configuration files: user credentials and system parameters (config/)."""
import copy
import os

from distributed_fs.fileio import read_json, write_json_atomic
from distributed_fs.paths import (
    CONFIG_DIR,
    DEFAULT_OPERATION_TIMEOUT,
    DEFAULT_SERVER_NAMES,
    MAX_FILE_SIZE,
    PERMISSIONS_FILE,
    SYSTEM_CONFIG_FILE,
    USERS_FILE,
    ensure_layout,
)

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(DEFAULT_SERVER_NAMES),
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": DEFAULT_OPERATION_TIMEOUT,
    "max_file_size": MAX_FILE_SIZE,
}


def ensure_config_files():
    """Create directories and default configuration files when missing."""
    ensure_layout()
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(USERS_FILE):
        write_json_atomic(USERS_FILE, copy.deepcopy(DEFAULT_USERS))
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json_atomic(SYSTEM_CONFIG_FILE, copy.deepcopy(DEFAULT_SYSTEM_CONFIG))
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json_atomic(PERMISSIONS_FILE, {})


def load_users():
    """Return the user table: {username: {"password": ...}}."""
    users = read_json(USERS_FILE, None)
    if not isinstance(users, dict):
        users = copy.deepcopy(DEFAULT_USERS)
    return users


def load_system_config():
    """Return system parameters merged with defaults and validated."""
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    servers = config.get("storage_servers")
    if not isinstance(servers, list) or not servers:
        config["storage_servers"] = list(DEFAULT_SERVER_NAMES)
    for key in ("max_clients", "cache_size", "operation_timeout", "max_file_size"):
        try:
            config[key] = int(config[key])
        except (TypeError, ValueError):
            config[key] = DEFAULT_SYSTEM_CONFIG[key]
    return config
