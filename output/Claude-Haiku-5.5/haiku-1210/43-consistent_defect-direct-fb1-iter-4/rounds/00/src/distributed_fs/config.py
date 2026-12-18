"""System and user configuration handling."""
import copy
import os

from distributed_fs import paths
from distributed_fs.jsonio import load_json, save_json

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "lock_timeout": 60,
    "replica_count": 3,  # capped at the number of storage servers (2)
    "max_file_size": 500 * 1024,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}


def ensure_default_config():
    """Create default configuration files if they do not exist."""
    os.makedirs(paths.CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(paths.SYSTEM_CONFIG_FILE):
        save_json(paths.SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(paths.USERS_FILE):
        users = {name: {"password": pwd} for name, pwd in DEFAULT_USERS.items()}
        save_json(paths.USERS_FILE, {"users": users})
    if not os.path.isfile(paths.FILE_INDEX_FILE):
        save_json(paths.FILE_INDEX_FILE, {"files": {}})


def load_system_config():
    """Return system parameters (defaults overridden by config/system.json)."""
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = load_json(paths.SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config


def load_users():
    """Return a mapping of username -> password."""
    data = load_json(paths.USERS_FILE, {})
    raw = data.get("users", {}) if isinstance(data, dict) else {}
    users = {}
    if isinstance(raw, dict):
        for name, info in raw.items():
            if isinstance(info, dict) and "password" in info:
                users[name] = str(info["password"])
    return users
