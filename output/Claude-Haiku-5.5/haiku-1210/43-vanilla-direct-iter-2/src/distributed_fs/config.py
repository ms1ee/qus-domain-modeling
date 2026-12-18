"""Paths, default configuration and configuration loading.

All system directories live under src/, regardless of the working directory.
"""

import copy
import os

from distributed_fs import fileio

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(BASE_DIR, "config")
CLIENTS_DIR = os.path.join(BASE_DIR, "clients")
SERVERS_DIR = os.path.join(BASE_DIR, "servers")
LOGS_DIR = os.path.join(BASE_DIR, "logs")
TEMP_DIR = os.path.join(BASE_DIR, "temp")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
OPERATIONS_LOG = os.path.join(LOGS_DIR, "operations.log")

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["servers/server1", "servers/server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "replicas": 2,
    "max_file_size": 500 * 1024,
}

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}


def ensure_config_files():
    """Create default configuration files if they do not exist."""
    if not os.path.isfile(SYSTEM_FILE):
        fileio.save_json(SYSTEM_FILE, copy.deepcopy(DEFAULT_SYSTEM_CONFIG))
    if not os.path.isfile(USERS_FILE):
        fileio.save_json(USERS_FILE, copy.deepcopy(DEFAULT_USERS))
    if not os.path.isfile(PERMISSIONS_FILE):
        fileio.save_json(PERMISSIONS_FILE, {})


def load_system_config():
    """Return the system configuration dictionary, filling in missing defaults."""
    data = fileio.load_json(SYSTEM_FILE, DEFAULT_SYSTEM_CONFIG)
    if not isinstance(data, dict):
        data = {}
    for key, value in DEFAULT_SYSTEM_CONFIG.items():
        data.setdefault(key, copy.deepcopy(value))
    return data


def load_users():
    """Return the user table: {username: {"password": ...}}."""
    data = fileio.load_json(USERS_FILE, DEFAULT_USERS)
    return data if isinstance(data, dict) else {}


def server_paths(cfg):
    """Absolute directories of the configured storage servers."""
    return [os.path.normpath(os.path.join(BASE_DIR, p)) for p in cfg["storage_servers"]]


def initialize_system():
    """Create all directory structures and default config files; return system config."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    ensure_config_files()
    cfg = load_system_config()
    for path in server_paths(cfg):
        os.makedirs(path, exist_ok=True)
    return cfg
