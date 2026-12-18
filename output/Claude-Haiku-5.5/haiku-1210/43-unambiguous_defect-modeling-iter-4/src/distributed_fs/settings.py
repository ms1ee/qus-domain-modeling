"""System configuration and user configuration handling."""
import os

from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import (
    PERMISSIONS_FILE,
    SERVER_NAMES,
    SYSTEM_FILE,
    USERS_FILE,
    ensure_layout,
)

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}

DEFAULT_SYSTEM = {
    "storage_server_count": len(SERVER_NAMES),
    "max_clients": 3,
    "cache_size": 10,
    "operation_timeout": 30,
    "max_file_size": 512000,
    "servers": list(SERVER_NAMES),
}


def ensure_default_configs():
    """Create directories and default configuration files when missing."""
    ensure_layout()
    if not os.path.exists(USERS_FILE):
        write_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.exists(SYSTEM_FILE):
        write_json(SYSTEM_FILE, DEFAULT_SYSTEM)
    if not os.path.exists(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def load_users():
    """Return the user configuration mapping username -> {"password": ...}."""
    data = read_json(USERS_FILE, None)
    if not isinstance(data, dict):
        data = DEFAULT_USERS
    return data


def load_system_config():
    """Return system parameters merged with defaults."""
    config = dict(DEFAULT_SYSTEM)
    stored = read_json(SYSTEM_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config
