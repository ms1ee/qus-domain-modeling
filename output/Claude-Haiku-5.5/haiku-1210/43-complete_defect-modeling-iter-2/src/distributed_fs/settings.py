"""Shared paths, default configuration and small JSON helpers."""
import copy
import json
import os
import uuid
from datetime import datetime

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
OPERATION_LOG_FILE = os.path.join(LOGS_DIR, "operations.log")

STORAGE_SERVER_IDS = ("server1", "server2")
REPLICA_COUNT = 2
PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
MAX_FILE_SIZE_BYTES = 500 * 1024

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM_CONFIG = {
    "storage_server_count": 2,
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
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


def write_json_atomic(path, data):
    """Write JSON atomically (temporary file followed by os.replace)."""
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    tmp_path = os.path.join(
        directory, f".{os.path.basename(path)}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
    )
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    os.replace(tmp_path, path)


def ensure_directories():
    """Create the directory structure used by the system."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for server_id in STORAGE_SERVER_IDS:
        os.makedirs(os.path.join(SERVERS_DIR, server_id), exist_ok=True)


def initialize_system():
    """Create directories and default configuration files when missing."""
    ensure_directories()
    if not os.path.isfile(USERS_FILE):
        write_json_atomic(USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json_atomic(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json_atomic(PERMISSIONS_FILE, {})


def load_system_config():
    """Return the effective system configuration as a dict."""
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    if not isinstance(stored, dict):
        stored = {}
    config = dict(DEFAULT_SYSTEM_CONFIG)
    minimums = {"max_clients": 1, "cache_size": 0, "operation_timeout": 1}
    for key, minimum in minimums.items():
        try:
            value = int(stored.get(key, config[key]))
        except (TypeError, ValueError):
            value = config[key]
        config[key] = value if value >= minimum else config[key]
    config["storage_server_count"] = len(STORAGE_SERVER_IDS)
    config["storage_servers"] = list(STORAGE_SERVER_IDS)
    return config
