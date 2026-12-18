"""Default configuration and loaders for users, system parameters and permissions."""

import copy
import os

from distributed_fs.paths import (
    CONFIG_DIR,
    PERMISSIONS_FILE,
    SERVER_NAMES,
    SYSTEM_FILE,
    USERS_FILE,
    read_json,
    write_json_atomic,
)

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
DEFAULT_PERMISSION = "private"
MAX_FILE_BYTES = 500 * 1024

DEFAULT_USERS = {
    "user1": {"password": "password123", "user_id": "user1"},
    "user2": {"password": "password234", "user_id": "user2"},
    "user3": {"password": "password345", "user_id": "user3"},
}

DEFAULT_SYSTEM = {
    "storage_servers": list(SERVER_NAMES),
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_bytes": MAX_FILE_BYTES,
}


def ensure_default_config():
    """Write default configuration files that do not exist yet."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(USERS_FILE):
        write_json_atomic(USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(SYSTEM_FILE):
        write_json_atomic(SYSTEM_FILE, DEFAULT_SYSTEM)
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json_atomic(PERMISSIONS_FILE, {})


def load_users():
    """Return mapping username -> {"password": ..., "user_id": ...}."""
    data = read_json(USERS_FILE, {})
    return data if isinstance(data, dict) else {}


def load_system_config():
    """Return the system configuration merged over the defaults."""
    config = copy.deepcopy(DEFAULT_SYSTEM)
    data = read_json(SYSTEM_FILE, {})
    if isinstance(data, dict):
        config.update(data)
    config["storage_servers"] = list(config.get("storage_servers", SERVER_NAMES))
    config["max_clients"] = int(config["max_clients"])
    config["cache_size"] = int(config["cache_size"])
    config["operation_timeout"] = float(config["operation_timeout"])
    return config
