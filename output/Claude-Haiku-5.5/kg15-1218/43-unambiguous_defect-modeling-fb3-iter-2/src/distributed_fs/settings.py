"""System layout creation and configuration loading."""
import copy
import os

from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import (
    CLIENTS_DIR,
    CONFIG_DIR,
    LOCK_DIR,
    LOGS_DIR,
    PERMISSIONS_FILE,
    SERVER_NAMES,
    SERVERS_DIR,
    SYSTEM_CONFIG_FILE,
    TEMP_DIR,
    USERS_FILE,
    server_root,
)

DEFAULT_SYSTEM_CONFIG = {
    "storage_server_count": 2,
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
}

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}


def ensure_layout():
    """Create all system directories and default configuration files."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, LOGS_DIR, TEMP_DIR, LOCK_DIR, SERVERS_DIR):
        os.makedirs(directory, exist_ok=True)
    for server in SERVER_NAMES:
        os.makedirs(server_root(server), exist_ok=True)
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(USERS_FILE):
        write_json(USERS_FILE, {"users": DEFAULT_USERS})
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def load_system_config():
    """Return the effective system configuration dictionary."""
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    for key in ("max_clients", "cache_size", "operation_timeout", "max_file_size"):
        try:
            config[key] = int(config[key])
        except (TypeError, ValueError):
            config[key] = DEFAULT_SYSTEM_CONFIG[key]
    # The storage server layout is fixed to two directories.
    config["storage_servers"] = list(SERVER_NAMES)
    config["storage_server_count"] = len(SERVER_NAMES)
    return config


def load_users():
    """Return the user table {username: {"password": ...}}."""
    data = read_json(USERS_FILE, {})
    if not isinstance(data, dict):
        return {}
    users = data.get("users", {})
    return users if isinstance(users, dict) else {}
