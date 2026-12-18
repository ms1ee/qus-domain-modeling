"""System configuration, user credentials and permission configuration."""

import copy
import os

from distributed_fs import paths
from distributed_fs.jsonio import read_json, write_json

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 8,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
    "permission_levels": ["full", "writable", "readonly", "private"],
}


def ensure_default_config():
    """Create default configuration files when they are missing (never overwrites)."""
    os.makedirs(paths.CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(paths.USERS_FILE):
        write_json(paths.USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(paths.SYSTEM_FILE):
        write_json(paths.SYSTEM_FILE, DEFAULT_SYSTEM)
    if not os.path.isfile(paths.PERMISSIONS_FILE):
        write_json(paths.PERMISSIONS_FILE, {})


def load_users():
    data = read_json(paths.USERS_FILE, DEFAULT_USERS)
    if not isinstance(data, dict):
        return dict(DEFAULT_USERS)
    return {str(k): str(v) for k, v in data.items()}


def load_system():
    config = copy.deepcopy(DEFAULT_SYSTEM)
    stored = read_json(paths.SYSTEM_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config


def load_permissions():
    data = read_json(paths.PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def save_permissions(permissions):
    write_json(paths.PERMISSIONS_FILE, permissions)
