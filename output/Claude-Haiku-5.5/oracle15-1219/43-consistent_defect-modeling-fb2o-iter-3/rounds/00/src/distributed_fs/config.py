"""Paths, default configuration and JSON helpers for the file system."""

import copy
import json
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # src/
CONFIG_DIR = os.path.join(BASE_DIR, "config")
CLIENTS_DIR = os.path.join(BASE_DIR, "clients")
SERVERS_DIR = os.path.join(BASE_DIR, "servers")
LOGS_DIR = os.path.join(BASE_DIR, "logs")
TEMP_DIR = os.path.join(BASE_DIR, "temp")

SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_CONFIG_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_LOG_FILE = os.path.join(LOGS_DIR, "system.log")
OPERATIONS_LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")
QUEUE_PREFIX = "queue_"

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
    "replica_count": 2,
}

DEFAULT_USERS = {
    "users": [
        {"username": "user1", "password": "password123"},
        {"username": "user2", "password": "password234"},
        {"username": "user3", "password": "password345"},
    ]
}


def read_json(path, default):
    """Read a JSON file, returning a copy of ``default`` if it is unavailable."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    """Atomically write ``data`` as JSON to ``path``."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    os.replace(tmp_path, path)


def ensure_default_config():
    """Create the default configuration files if they do not exist."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(USERS_CONFIG_FILE):
        write_json(USERS_CONFIG_FILE, DEFAULT_USERS)


def load_system_config():
    """Return the system configuration merged over the defaults."""
    ensure_default_config()
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    if isinstance(stored, dict):
        for key in DEFAULT_SYSTEM_CONFIG:
            if key in stored:
                config[key] = stored[key]
    return config


def load_users():
    """Return a mapping of username to password from the users configuration."""
    ensure_default_config()
    data = read_json(USERS_CONFIG_FILE, DEFAULT_USERS)
    users = {}
    if isinstance(data, dict):
        for entry in data.get("users", []):
            if isinstance(entry, dict) and "username" in entry:
                users[str(entry["username"])] = str(entry.get("password", ""))
    return users


def ensure_directories(server_ids):
    """Create the standard directory structure and the storage server folders."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for server_id in server_ids:
        os.makedirs(os.path.join(SERVERS_DIR, server_id), exist_ok=True)
