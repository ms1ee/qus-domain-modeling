"""System and user configuration stored in config/."""
import copy
import os

from distributed_fs import paths
from distributed_fs.jsonstore import read_json, write_json

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(paths.STORAGE_SERVERS),
    "replicas": 2,
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
    "max_disk_usage": 100 * 1024 * 1024,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}


def ensure_default_config():
    """Create default configuration files that do not yet exist."""
    os.makedirs(paths.CONFIG_DIR, exist_ok=True)
    if not os.path.exists(paths.SYSTEM_CONFIG_FILE):
        write_json(paths.SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.exists(paths.USERS_FILE):
        write_json(paths.USERS_FILE, {"users": DEFAULT_USERS})
    if not os.path.exists(paths.PERMISSIONS_FILE):
        write_json(paths.PERMISSIONS_FILE, {})


def load_system_config():
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(paths.SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config


def load_users():
    """Return a mapping of username -> password."""
    data = read_json(paths.USERS_FILE, {})
    if not isinstance(data, dict):
        return {}
    users = data.get("users", {})
    return dict(users) if isinstance(users, dict) else {}
