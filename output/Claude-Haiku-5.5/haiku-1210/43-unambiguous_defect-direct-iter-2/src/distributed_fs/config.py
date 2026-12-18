"""System layout creation and configuration loading."""

import copy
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

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "replication_factor": 2,
    "max_clients": 3,
    "cache_size": 10,
    "operation_timeout": 30,
    "max_file_size": 512000,
}


def ensure_layout():
    """Create all directories and default configuration files if missing.

    Existing configuration files are never overwritten.
    """
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    if not os.path.isfile(USERS_FILE):
        write_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})
    for server in load_system_config()["storage_servers"]:
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)


def load_users():
    users = read_json(USERS_FILE, DEFAULT_USERS)
    return users if isinstance(users, dict) else copy.deepcopy(DEFAULT_USERS)


def load_system_config():
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config
