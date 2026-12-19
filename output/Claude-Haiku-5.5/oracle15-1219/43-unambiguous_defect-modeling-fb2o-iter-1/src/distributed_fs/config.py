"""System and user configuration handling."""
import copy
import os

from distributed_fs.jsonfile import load_json, save_json
from distributed_fs.paths import (
    CONFIG_DIR,
    PERMISSIONS_FILE,
    STORAGE_SERVER_IDS,
    SYSTEM_CONFIG_FILE,
    USERS_FILE,
)

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
MAX_FILE_BYTES = 500 * 1024

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(STORAGE_SERVER_IDS),
    "max_clients": 3,
    "cache_size": 10,
    "operation_timeout": 30,
    "max_file_size_bytes": MAX_FILE_BYTES,
}


def ensure_config():
    """Create default configuration files when they are missing."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.exists(USERS_FILE):
        save_json(
            USERS_FILE,
            {"users": {name: {"password": pwd} for name, pwd in DEFAULT_USERS.items()}},
        )
    if not os.path.exists(SYSTEM_CONFIG_FILE):
        save_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.exists(PERMISSIONS_FILE):
        save_json(PERMISSIONS_FILE, {})


def load_system_config():
    """Return the system configuration merged over the defaults."""
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = load_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config


def load_users():
    """Return a mapping of username to password from the user configuration."""
    data = load_json(USERS_FILE, {"users": {}})
    users = data.get("users", {}) if isinstance(data, dict) else {}
    result = {}
    for name, info in users.items():
        if isinstance(info, dict) and "password" in info:
            result[name] = str(info["password"])
    return result


def load_permissions():
    """Return the permission table (file identifier -> level)."""
    data = load_json(PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def save_permissions(data):
    """Persist the permission table."""
    save_json(PERMISSIONS_FILE, data)
