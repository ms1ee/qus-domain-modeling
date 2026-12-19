"""Paths, default settings and directory/config bootstrapping for the file system."""

import os

from distributed_fs.jsonio import read_json, write_json

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system_config.json")
# Access permissions and file metadata (permission level per file identifier).
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
SYSTEM_LOG_FILE = os.path.join(LOGS_DIR, "system.log")
OPERATIONS_LOG_FILE = os.path.join(LOGS_DIR, "operations.log")

SERVER_NAMES = ("server1", "server2")
MAX_CLIENTS = 3
CACHE_SIZE = 5
OPERATION_TIMEOUT = 60
MAX_FILE_SIZE = 500 * 1024
READ_RETRY_ATTEMPTS = 5
READ_RETRY_DELAY = 0.1
LOCK_WAIT_SECONDS = 5

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(SERVER_NAMES),
    "max_clients": MAX_CLIENTS,
    "cache_size": CACHE_SIZE,
    "operation_timeout": OPERATION_TIMEOUT,
    "max_file_size": MAX_FILE_SIZE,
}


def ensure_structure():
    """Create required directories and default configuration files if missing."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for server in SERVER_NAMES:
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)

    if not os.path.isfile(USERS_FILE):
        write_json(USERS_FILE, {name: {"password": pwd} for name, pwd in DEFAULT_USERS.items()})
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def load_system_config():
    """Load system parameters; storage servers are fixed to the two configured directories."""
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    config = dict(DEFAULT_SYSTEM_CONFIG)
    if isinstance(stored, dict):
        for key in ("max_clients", "cache_size", "operation_timeout", "max_file_size"):
            if key in stored:
                try:
                    config[key] = int(stored[key])
                except (TypeError, ValueError):
                    pass
    config["storage_servers"] = list(SERVER_NAMES)
    return config
