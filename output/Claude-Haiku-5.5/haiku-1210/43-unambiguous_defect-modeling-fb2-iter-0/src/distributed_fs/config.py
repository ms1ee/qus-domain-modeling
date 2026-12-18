"""Paths, default configuration and small JSON helpers."""
import copy
import json
import os

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")

SERVER_IDS = ("server1", "server2")
REPLICA_COUNT = 2
PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
MAX_FILE_BYTES = 500 * 1024

DEFAULT_USERS = {
    "users": [
        {"username": "user1", "password": "password123"},
        {"username": "user2", "password": "password234"},
        {"username": "user3", "password": "password345"},
    ]
}

DEFAULT_SYSTEM = {
    "storage_servers": list(SERVER_IDS),
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size_bytes": MAX_FILE_BYTES,
}


def read_json(path, default):
    """Read a JSON file, returning a deep copy of ``default`` on failure."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json_atomic(path, data):
    """Write JSON to ``path`` through a temporary file and an atomic replace."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = "%s.%d.tmp" % (path, os.getpid())
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    os.replace(tmp_path, path)


def ensure_dirs():
    """Create the system directory layout under src/."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for server_id in SERVER_IDS:
        os.makedirs(os.path.join(SERVERS_DIR, server_id), exist_ok=True)


def ensure_config_files():
    """Create default configuration files when they are missing."""
    if not os.path.exists(USERS_FILE):
        write_json_atomic(USERS_FILE, DEFAULT_USERS)
    if not os.path.exists(SYSTEM_FILE):
        write_json_atomic(SYSTEM_FILE, DEFAULT_SYSTEM)
    if not os.path.exists(PERMISSIONS_FILE):
        write_json_atomic(PERMISSIONS_FILE, {"file_permissions": {}})


def load_system_config():
    """Return the system configuration dictionary with all keys filled in."""
    config = copy.deepcopy(DEFAULT_SYSTEM)
    stored = read_json(SYSTEM_FILE, {})
    if isinstance(stored, dict):
        for key in DEFAULT_SYSTEM:
            if key in stored:
                config[key] = stored[key]
    config["storage_servers"] = list(SERVER_IDS)
    config["storage_server_count"] = len(SERVER_IDS)
    for key in ("max_clients", "cache_size", "operation_timeout", "max_file_size_bytes"):
        try:
            config[key] = int(config[key])
        except (TypeError, ValueError):
            config[key] = int(DEFAULT_SYSTEM[key])
    return config


def load_users():
    """Return the list of configured users (dicts with username/password)."""
    data = read_json(USERS_FILE, DEFAULT_USERS)
    users = data.get("users", []) if isinstance(data, dict) else []
    return users if isinstance(users, list) else []
