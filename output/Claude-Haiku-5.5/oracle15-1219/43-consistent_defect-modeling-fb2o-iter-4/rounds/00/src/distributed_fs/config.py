"""System paths, default configuration and JSON helpers.

All system directories (config/, clients/, servers/, logs/, temp/) live under
src/, regardless of the current working directory.
"""

import json
import os

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
SYSTEM_LOG_FILE = os.path.join(LOGS_DIR, "system.log")
OPERATIONS_LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
INDEX_FILE = os.path.join(SERVERS_DIR, "index.json")

STORAGE_SERVER_IDS = ("server1", "server2")
REPLICA_COUNT = 2
MAX_CLIENTS = 3
CACHE_SIZE = 5
OPERATION_TIMEOUT_SECONDS = 60
MAX_FILE_BYTES = 500 * 1024

PERMISSION_ALIASES = {
    "shared": "full",
    "full": "full",
    "writable": "writable",
    "readonly": "readonly",
    "private": "private",
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(STORAGE_SERVER_IDS),
    "storage_server_count": len(STORAGE_SERVER_IDS),
    "max_clients": MAX_CLIENTS,
    "cache_size": CACHE_SIZE,
    "operation_timeout_seconds": OPERATION_TIMEOUT_SECONDS,
    "replica_count": REPLICA_COUNT,
    "max_file_bytes": MAX_FILE_BYTES,
}


def read_json(path, default=None):
    """Read a JSON file, returning ``default`` when it is missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def write_json(path, data):
    """Atomically write ``data`` as JSON to ``path``."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp_path, path)


def ensure_directories():
    """Create the directory layout and default configuration files if missing."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for server_id in STORAGE_SERVER_IDS:
        os.makedirs(os.path.join(SERVERS_DIR, server_id), exist_ok=True)
    if not os.path.exists(USERS_FILE):
        write_json(USERS_FILE, {"users": dict(DEFAULT_USERS)})
    if not os.path.exists(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)


def load_users():
    """Return a mapping of username -> password from the user configuration."""
    data = read_json(USERS_FILE, {})
    users = data.get("users", {}) if isinstance(data, dict) else {}
    return users if isinstance(users, dict) else {}


def load_system_config():
    """Return the system configuration merged over the defaults."""
    config = dict(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config


def client_id_for_pid(pid):
    """Client identifier derived from the process id."""
    return f"client_{pid}"
