"""System and user configuration stored in config/."""
import os

from distributed_fs.fileutil import read_json, write_json_atomic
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
    "storage_server_count": len(SERVER_NAMES),
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 60,
    "max_file_size": 500 * 1024,
}


def ensure_config_files():
    """Create default configuration files when they are missing."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(USERS_FILE):
        write_json_atomic(USERS_FILE, {"users": DEFAULT_USERS})
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json_atomic(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json_atomic(PERMISSIONS_FILE, {})


def load_users():
    """Return a mapping of username -> password."""
    data = read_json(USERS_FILE, {})
    users = data.get("users", {}) if isinstance(data, dict) else {}
    return users if isinstance(users, dict) else {}


def load_system_config():
    """Return the system configuration dictionary."""
    config = dict(DEFAULT_SYSTEM_CONFIG)
    data = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(data, dict):
        config.update(data)
    # The storage server layout is fixed.
    config["storage_servers"] = list(SERVER_NAMES)
    config["storage_server_count"] = len(SERVER_NAMES)
    return config
