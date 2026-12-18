"""Shared paths, constants, configuration files and JSON helpers."""
import copy
import json
import os
from datetime import datetime

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")
LOCKS_DIR = os.path.join(TEMP_DIR, "locks")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
INDEX_FILE = os.path.join(SERVERS_DIR, "index.json")
LOG_FILE = os.path.join(LOGS_DIR, "operations.log")

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
MAX_CLIENTS = 3
CACHE_SIZE = 5
OPERATION_TIMEOUT = 30
MAX_FILE_BYTES = 500 * 1024

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM = {
    "storage_servers": ["server1", "server2"],
    "max_clients": MAX_CLIENTS,
    "cache_capacity": CACHE_SIZE,
    "operation_timeout": OPERATION_TIMEOUT,
}


def now_iso():
    return datetime.now().isoformat(timespec="seconds")


def read_json(path, default):
    """Read a JSON file; return a copy of ``default`` if missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    """Atomically write JSON data (write to a temp file, then replace)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    os.replace(tmp_path, path)


def ensure_config():
    """Create default configuration files if they do not exist."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(USERS_FILE):
        users = {
            name: {"user_id": name, "password": password}
            for name, password in DEFAULT_USERS.items()
        }
        write_json(USERS_FILE, {"users": users})
    if not os.path.isfile(SYSTEM_FILE):
        write_json(SYSTEM_FILE, DEFAULT_SYSTEM)
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def load_system_config():
    config = copy.deepcopy(DEFAULT_SYSTEM)
    config.update(read_json(SYSTEM_FILE, {}))
    return config


def load_users():
    return read_json(USERS_FILE, {"users": {}}).get("users", {})


def ensure_layout():
    """Create the directory layout (idempotent)."""
    ensure_config()
    for directory in (CLIENTS_DIR, LOGS_DIR, TEMP_DIR, LOCKS_DIR, SERVERS_DIR):
        os.makedirs(directory, exist_ok=True)
    for server_id in load_system_config()["storage_servers"]:
        os.makedirs(os.path.join(SERVERS_DIR, str(server_id)), exist_ok=True)
