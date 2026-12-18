"""System configuration, user configuration and directory layout."""
import os

from distributed_fs.fileio import read_json, write_json_atomic
from distributed_fs.paths import (
    CLIENTS_DIR,
    CONFIG_DIR,
    LOGS_DIR,
    PERMISSIONS_FILE,
    SERVERS_DIR,
    SYSTEM_CONFIG_FILE,
    TEMP_DIR,
    USERS_FILE,
)

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
}


def ensure_directories():
    """Create the system directory structure if it is missing."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for server in DEFAULT_SYSTEM_CONFIG["storage_servers"]:
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)


def ensure_config_files():
    """Create default configuration files that do not exist yet."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.exists(USERS_FILE):
        write_json_atomic(USERS_FILE, DEFAULT_USERS)
    if not os.path.exists(SYSTEM_CONFIG_FILE):
        write_json_atomic(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.exists(PERMISSIONS_FILE):
        write_json_atomic(PERMISSIONS_FILE, {})


def load_users():
    """Return the user table: {username: {"password": ...}}."""
    data = read_json(USERS_FILE, DEFAULT_USERS)
    return data if isinstance(data, dict) else dict(DEFAULT_USERS)


def load_system_config():
    """Return the system configuration merged with the defaults."""
    config = dict(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config
