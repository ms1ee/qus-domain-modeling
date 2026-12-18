"""Shared paths, default settings and JSON helpers."""

import copy
import json
import os
import time

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # src/
CONFIG_DIR = os.path.join(BASE_DIR, "config")
CLIENTS_DIR = os.path.join(BASE_DIR, "clients")
SERVERS_DIR = os.path.join(BASE_DIR, "servers")
LOGS_DIR = os.path.join(BASE_DIR, "logs")
TEMP_DIR = os.path.join(BASE_DIR, "temp")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")
OPERATIONS_LOG = os.path.join(LOGS_DIR, "operations.log")
SYSTEM_LOG = os.path.join(LOGS_DIR, "system.log")

SERVER_NAMES = ("server1", "server2")
MAX_CLIENTS = 3
CACHE_SIZE = 5
DEFAULT_OPERATION_TIMEOUT = 60
REPLICA_COUNT = 2
MAX_FILE_SIZE = 500 * 1024

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}

DEFAULT_SYSTEM = {
    "storage_servers": list(SERVER_NAMES),
    "replica_count": REPLICA_COUNT,
    "max_clients": MAX_CLIENTS,
    "cache_size": CACHE_SIZE,
    "operation_timeout": DEFAULT_OPERATION_TIMEOUT,
    "max_file_size": MAX_FILE_SIZE,
}


def ensure_directories():
    """Create the system directory structure if it is missing."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for name in SERVER_NAMES:
        os.makedirs(os.path.join(SERVERS_DIR, name), exist_ok=True)


def ensure_default_configs():
    """Create default configuration files that do not exist yet."""
    defaults = (
        (USERS_FILE, DEFAULT_USERS),
        (SYSTEM_FILE, DEFAULT_SYSTEM),
        (PERMISSIONS_FILE, {}),
    )
    for path, default in defaults:
        if not os.path.exists(path):
            write_json(path, default)


def read_json(path, default):
    """Read a JSON file; return a copy of ``default`` if missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    """Atomically write ``data`` as JSON to ``path``."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = "%s.%d.tmp" % (path, os.getpid())
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    for attempt in range(5):
        try:
            os.replace(tmp_path, path)
            return
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(0.05)
