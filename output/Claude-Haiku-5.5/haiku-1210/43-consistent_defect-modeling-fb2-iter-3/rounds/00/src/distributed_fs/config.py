"""Loading and creating configuration files stored in config/."""
import copy
import os

from distributed_fs import paths
from distributed_fs.fileutil import read_json, write_json

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(paths.DEFAULT_SERVER_IDS),
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 60,
    "max_file_size": 500 * 1024,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_PERMISSION_POLICY = {
    "owner": ["read", "write", "delete"],
    "levels": {
        "full": ["read", "write", "delete"],
        "writable": ["read", "write"],
        "readonly": ["read"],
        "private": [],
    },
}


def ensure_default_configs():
    """Create default configuration files when they are missing."""
    os.makedirs(paths.CONFIG_DIR, exist_ok=True)
    defaults = (
        (paths.SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG),
        (paths.USERS_FILE, DEFAULT_USERS),
        (paths.PERMISSIONS_FILE, DEFAULT_PERMISSION_POLICY),
    )
    for path, default in defaults:
        if not os.path.isfile(path):
            write_json(path, default)


def load_system_config():
    """Return system configuration merged over the defaults."""
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    data = read_json(paths.SYSTEM_CONFIG_FILE, {})
    if isinstance(data, dict):
        config.update(data)
    return config


def load_users():
    """Return a mapping of username to password."""
    data = read_json(paths.USERS_FILE, DEFAULT_USERS)
    if not isinstance(data, dict):
        return copy.deepcopy(DEFAULT_USERS)
    users = {}
    for name, value in data.items():
        if isinstance(value, dict):
            value = value.get("password")
        if isinstance(value, str):
            users[str(name)] = value
    return users


def load_permission_policy():
    """Return the permission policy mapping operations to allowed levels."""
    data = read_json(paths.PERMISSIONS_FILE, DEFAULT_PERMISSION_POLICY)
    if not isinstance(data, dict):
        return copy.deepcopy(DEFAULT_PERMISSION_POLICY)
    policy = copy.deepcopy(DEFAULT_PERMISSION_POLICY)
    policy.update(data)
    return policy
