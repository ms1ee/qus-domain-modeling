"""System paths, default configuration and JSON helpers.

All system directories live under src/ regardless of the working directory.
"""

import copy
import json
import os

SRC_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(SRC_ROOT, "config")
CLIENTS_DIR = os.path.join(SRC_ROOT, "clients")
SERVERS_DIR = os.path.join(SRC_ROOT, "servers")
LOGS_DIR = os.path.join(SRC_ROOT, "logs")
TEMP_DIR = os.path.join(SRC_ROOT, "temp")

LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_FILE = os.path.join(CONFIG_DIR, "system.json")
ACCESS_FILE = os.path.join(CONFIG_DIR, "access_rules.json")
INDEX_FILE = os.path.join(SERVERS_DIR, "file_index.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")

SERVER_IDS = ("server1", "server2")
PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
MAX_CLIENTS = 3
CACHE_CAPACITY = 5
OPERATION_TIMEOUT = 30
MAX_FILE_SIZE = 500 * 1024
REPLICA_COUNT = 2

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}

DEFAULT_SYSTEM = {
    "storage_servers": list(SERVER_IDS),
    "max_clients": MAX_CLIENTS,
    "cache_capacity": CACHE_CAPACITY,
    "operation_timeout": OPERATION_TIMEOUT,
    "max_file_size": MAX_FILE_SIZE,
    "replica_count": REPLICA_COUNT,
}


def ensure_directories():
    """Create the system directory structure if it does not exist."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for server_id in SERVER_IDS:
        os.makedirs(os.path.join(SERVERS_DIR, server_id), exist_ok=True)


def ensure_config_files():
    """Create default configuration files that are missing."""
    if not os.path.exists(USERS_FILE):
        write_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.exists(SYSTEM_FILE):
        write_json(SYSTEM_FILE, DEFAULT_SYSTEM)
    if not os.path.exists(ACCESS_FILE):
        write_json(ACCESS_FILE, {})


def read_json(path, default):
    """Read a JSON file; return a copy of default if missing or invalid."""
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    """Atomically write data as JSON (temporary file followed by replace)."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, sort_keys=True)
    os.replace(tmp_path, path)
