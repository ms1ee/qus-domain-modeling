"""System bootstrap: directory layout and default configuration."""
import copy
import os

from distributed_fs.jsonio import load_json, save_json
from distributed_fs.paths import (
    CLIENTS_DIR,
    CONFIG_DIR,
    LOGS_DIR,
    PERMISSIONS_FILE,
    SERVERS_DIR,
    STORAGE_SERVERS,
    SYSTEM_FILE,
    TEMP_DIR,
    USERS_FILE,
)

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 512000,
    "replication_factor": 2,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}


def ensure_base_dirs():
    """Create the directory layout and default configuration files if missing."""
    directories = [CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR]
    directories += [os.path.join(SERVERS_DIR, server) for server in STORAGE_SERVERS]
    for directory in directories:
        os.makedirs(directory, exist_ok=True)
    if not os.path.isfile(SYSTEM_FILE):
        save_json(SYSTEM_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(USERS_FILE):
        save_json(USERS_FILE, {"users": {name: {"password": pw} for name, pw in DEFAULT_USERS.items()}})
    if not os.path.isfile(PERMISSIONS_FILE):
        save_json(PERMISSIONS_FILE, {})


def load_system_config():
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = load_json(SYSTEM_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    config["cache_size"] = int(config.get("cache_size", 5))
    config["max_clients"] = int(config.get("max_clients", 3))
    config["max_file_size"] = int(config.get("max_file_size", 512000))
    return config


def load_users():
    """Return the mapping username -> {"password": ...}."""
    data = load_json(USERS_FILE, {})
    users = data.get("users", {}) if isinstance(data, dict) else {}
    return users if isinstance(users, dict) else {}
