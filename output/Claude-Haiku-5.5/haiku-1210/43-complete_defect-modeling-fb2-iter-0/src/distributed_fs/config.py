"""Paths, default settings and directory layout."""
import copy
import os

from distributed_fs.fsutil import read_json, write_json_atomic

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")
LOCK_DIR = os.path.join(TEMP_DIR, "locks")
# Operation queue files live directly in temp/ (named queue_*.json).
QUEUE_DIR = TEMP_DIR
SESSION_FILE = os.path.join(TEMP_DIR, "sessions.json")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_CONFIG_FILE = os.path.join(CONFIG_DIR, "users.json")
LOG_FILE = os.path.join(LOGS_DIR, "operations.log")

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
OPERATION_TIMEOUT = 30
MAX_FILE_SIZE = 500 * 1024

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}

DEFAULT_SERVER_NAMES = ("server1", "server2")

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(DEFAULT_SERVER_NAMES),
    "storage_server_count": len(DEFAULT_SERVER_NAMES),
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": OPERATION_TIMEOUT,
    "max_file_size": MAX_FILE_SIZE,
    "replica_count": 2,
}


def ensure_layout():
    """Create all required directories and default configuration files if missing."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR, LOCK_DIR):
        os.makedirs(directory, exist_ok=True)
    for name in DEFAULT_SERVER_NAMES:
        os.makedirs(os.path.join(SERVERS_DIR, name), exist_ok=True)
    if not os.path.isfile(USERS_CONFIG_FILE):
        write_json_atomic(USERS_CONFIG_FILE, {"users": copy.deepcopy(DEFAULT_USERS)})
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json_atomic(SYSTEM_CONFIG_FILE, copy.deepcopy(DEFAULT_SYSTEM_CONFIG))


def load_system_config():
    """Load system.json merged over the defaults and make sure server dirs exist."""
    cfg = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    loaded = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(loaded, dict):
        cfg.update(loaded)
    names = cfg.get("storage_servers") or list(DEFAULT_SERVER_NAMES)
    cfg["storage_servers"] = list(names)
    cfg["storage_server_count"] = len(names)
    for name in names:
        os.makedirs(os.path.join(SERVERS_DIR, name), exist_ok=True)
    return cfg
