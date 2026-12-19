"""System configuration, user configuration and directory layout."""

import copy
import os

from distributed_fs import paths
from distributed_fs.util import load_json, save_json

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}

DEFAULT_SYSTEM = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 60,
    "max_file_size": 512000,
}


def ensure_layout():
    """Create all required directories and default configuration files."""
    for directory in (
        paths.CLIENTS_DIR,
        paths.SERVERS_DIR,
        paths.CONFIG_DIR,
        paths.LOGS_DIR,
        paths.TEMP_DIR,
    ):
        os.makedirs(directory, exist_ok=True)
    for server in DEFAULT_SYSTEM["storage_servers"]:
        os.makedirs(os.path.join(paths.SERVERS_DIR, server), exist_ok=True)
    if not os.path.exists(paths.USERS_FILE):
        save_json(paths.USERS_FILE, DEFAULT_USERS)
    if not os.path.exists(paths.SYSTEM_FILE):
        save_json(paths.SYSTEM_FILE, DEFAULT_SYSTEM)
    if not os.path.exists(paths.PERMISSIONS_FILE):
        save_json(paths.PERMISSIONS_FILE, {})


def load_system_config():
    config = copy.deepcopy(DEFAULT_SYSTEM)
    config.update(load_json(paths.SYSTEM_FILE, {}))
    config["cache_size"] = int(config["cache_size"])
    config["max_clients"] = int(config["max_clients"])
    config["operation_timeout"] = float(config["operation_timeout"])
    config["max_file_size"] = int(config["max_file_size"])
    return config


def load_users():
    return load_json(paths.USERS_FILE, DEFAULT_USERS)


def load_permissions():
    return load_json(paths.PERMISSIONS_FILE, {})


def save_permissions(data):
    save_json(paths.PERMISSIONS_FILE, data)
