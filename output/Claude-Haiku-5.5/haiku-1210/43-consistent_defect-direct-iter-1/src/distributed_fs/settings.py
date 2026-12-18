"""System configuration, user configuration and directory layout."""
import os

from distributed_fs.jsonstore import read_json, write_json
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

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "replicas": 2,
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 60,
    "max_file_size": 512000,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}


def ensure_layout():
    """Create all required directories and default configuration files if missing."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for server in DEFAULT_SYSTEM_CONFIG["storage_servers"]:
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, dict(DEFAULT_SYSTEM_CONFIG))
    if not os.path.isfile(USERS_FILE):
        write_json(USERS_FILE, dict(DEFAULT_USERS))
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def load_system_config():
    """Return system parameters merged over the defaults."""
    config = dict(DEFAULT_SYSTEM_CONFIG)
    data = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(data, dict):
        config.update(data)
    config["storage_servers"] = list(config["storage_servers"])
    return config


def load_users():
    """Return the mapping of username to password from the user configuration."""
    users = read_json(USERS_FILE, None)
    if not isinstance(users, dict):
        return dict(DEFAULT_USERS)
    return users
