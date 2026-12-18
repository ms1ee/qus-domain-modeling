"""Paths, default configuration and JSON helpers shared by all modules.

All system directories live under src/ regardless of the working directory.
"""

import copy
import json
import os
import threading

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CONFIG_DIR = os.path.join(BASE_DIR, "config")
CLIENTS_DIR = os.path.join(BASE_DIR, "clients")
SERVERS_DIR = os.path.join(BASE_DIR, "servers")
LOGS_DIR = os.path.join(BASE_DIR, "logs")
TEMP_DIR = os.path.join(BASE_DIR, "temp")

LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_CONFIG_FILE = os.path.join(CONFIG_DIR, "users.json")
REGISTRY_FILE = os.path.join(SERVERS_DIR, "registry.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")

STORAGE_SERVER_NAMES = ("server1", "server2")
PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
OPERATION_TIMEOUT = 30

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 10,
    "operation_timeout": 30,
    "max_file_size": 512000,
    "replication_factor": 2,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

_write_lock = threading.Lock()


def server_dir(name):
    """Return the directory of a storage server, e.g. src/servers/server1."""
    return os.path.join(SERVERS_DIR, name)


def read_json(path, default):
    """Read a JSON file, returning a copy of ``default`` if it is missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    """Atomically write ``data`` as JSON to ``path``."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    with _write_lock:
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
        os.replace(tmp_path, path)


def ensure_dirs():
    """Create the directory layout and default configuration files if missing."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for name in STORAGE_SERVER_NAMES:
        os.makedirs(server_dir(name), exist_ok=True)
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(USERS_CONFIG_FILE):
        write_json(USERS_CONFIG_FILE, DEFAULT_USERS)


def load_system_config():
    """Return the system configuration merged over the defaults."""
    stored = read_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    if isinstance(stored, dict):
        config.update(stored)
    return config


def load_users():
    """Return a dict mapping username to password from config/users.json."""
    users = read_json(USERS_CONFIG_FILE, DEFAULT_USERS)
    if not isinstance(users, dict):
        return copy.deepcopy(DEFAULT_USERS)
    return users
