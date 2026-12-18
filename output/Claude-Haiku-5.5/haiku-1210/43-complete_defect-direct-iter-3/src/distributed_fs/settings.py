"""Paths, constants and default configuration.

All system directories live under src/, regardless of the working directory.
"""

import copy
import os

from distributed_fs import jsonstore

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
OPERATION_LOG = os.path.join(LOGS_DIR, "operations.log")

DEFAULT_TIMEOUT = 30.0

DEFAULT_SYSTEM = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,            # cache capacity limit, in number of files
    "operation_timeout": 30,    # seconds
    "max_file_size_kb": 500,
}

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}


def ensure_dirs():
    """Create the required directory structure if it does not exist."""
    for path in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(path, exist_ok=True)
    for server in DEFAULT_SYSTEM["storage_servers"]:
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)


def ensure_default_configs():
    """Create directories and any missing configuration files."""
    ensure_dirs()
    if not os.path.isfile(USERS_FILE):
        jsonstore.write_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(SYSTEM_FILE):
        jsonstore.write_json(SYSTEM_FILE, DEFAULT_SYSTEM)
    if not os.path.isfile(PERMISSIONS_FILE):
        jsonstore.write_json(PERMISSIONS_FILE, {})


def load_system_config():
    """Return system configuration merged over the defaults."""
    config = copy.deepcopy(DEFAULT_SYSTEM)
    stored = jsonstore.read_json(SYSTEM_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config
