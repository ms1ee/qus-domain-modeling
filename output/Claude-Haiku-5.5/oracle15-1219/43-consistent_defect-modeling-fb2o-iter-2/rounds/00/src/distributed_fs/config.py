"""System and user configuration stored in config/."""
import copy
import os

from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import (
    CLIENTS_DIR,
    CONFIG_DIR,
    LOGS_DIR,
    SERVERS_DIR,
    SYSTEM_CONFIG_FILE,
    TEMP_DIR,
    USERS_FILE,
    server_dir,
)

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "lock_stale_timeout": 60,
    "max_file_size": 512000,
}

DEFAULT_USERS = {
    "users": [
        {"username": "user1", "password": "password123"},
        {"username": "user2", "password": "password234"},
        {"username": "user3", "password": "password345"},
    ]
}


def ensure_system_layout():
    """Create the directory structure and default configuration files if needed."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(USERS_FILE):
        write_json(USERS_FILE, DEFAULT_USERS)
    config = load_system_config()
    for server_id in config["storage_servers"]:
        os.makedirs(server_dir(server_id), exist_ok=True)


def load_system_config():
    """Return system parameters, falling back to defaults for missing keys."""
    merged = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        merged.update(stored)
    return merged


def load_users():
    """Return a mapping of username -> password."""
    data = read_json(USERS_FILE, DEFAULT_USERS)
    users = {}
    for entry in data.get("users", []):
        if isinstance(entry, dict) and "username" in entry:
            users[entry["username"]] = entry.get("password", "")
    return users
