"""Paths, default configuration and shared constants of the file system."""

import copy
import os
import re

from distributed_fs.jsonio import read_json, write_json

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

SYSTEM_LOG_FILE = os.path.join(LOGS_DIR, "system.log")
OPERATIONS_LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
METADATA_FILE = os.path.join(CONFIG_DIR, "file_metadata.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
QUEUE_PREFIX = "queue_"

MAX_FILE_BYTES = 500 * 1024
MAX_NAME_LENGTH = 100

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_capacity": 5,
    "operation_timeout": 60,
    "replication_factor": 2,
}

DEFAULT_USERS = [
    {"username": "user1", "password": "password123"},
    {"username": "user2", "password": "password234"},
    {"username": "user3", "password": "password345"},
]

_INT_KEYS = ("max_clients", "cache_capacity", "operation_timeout", "replication_factor")
_NAME_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]*")


def valid_file_name(name):
    """Return True when name is a safe file name."""
    if not isinstance(name, str) or not name or len(name) > MAX_NAME_LENGTH:
        return False
    return _NAME_RE.fullmatch(name) is not None


def ensure_directories(server_names=None):
    """Create the system directory structure (idempotent)."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for server in server_names or DEFAULT_SYSTEM_CONFIG["storage_servers"]:
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)


def ensure_default_configs():
    """Create default configuration and data files when they are missing."""
    if not os.path.exists(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.exists(USERS_FILE):
        write_json(USERS_FILE, {"users": DEFAULT_USERS})
    for path in (PERMISSIONS_FILE, METADATA_FILE):
        if not os.path.exists(path):
            write_json(path, {})


def load_system_config():
    """Load system parameters, falling back to defaults for missing values."""
    data = read_json(SYSTEM_CONFIG_FILE, {})
    if not isinstance(data, dict):
        data = {}
    cfg = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    for key in cfg:
        if key in data:
            cfg[key] = data[key]
    servers = cfg["storage_servers"]
    if (
        not isinstance(servers, list)
        or not servers
        or not all(isinstance(s, str) and _NAME_RE.fullmatch(s) for s in servers)
    ):
        cfg["storage_servers"] = list(DEFAULT_SYSTEM_CONFIG["storage_servers"])
    for key in _INT_KEYS:
        try:
            cfg[key] = int(cfg[key])
        except (TypeError, ValueError):
            cfg[key] = DEFAULT_SYSTEM_CONFIG[key]
    return cfg


def load_users():
    """Return a mapping of username to password from the user configuration."""
    data = read_json(USERS_FILE, {"users": DEFAULT_USERS})
    users = {}
    entries = data.get("users", []) if isinstance(data, dict) else []
    for entry in entries:
        if isinstance(entry, dict) and "username" in entry and "password" in entry:
            users[str(entry["username"])] = str(entry["password"])
    return users


def initialize_system():
    """Create directories and default configuration; return the system config."""
    ensure_directories()
    ensure_default_configs()
    cfg = load_system_config()
    ensure_directories(cfg["storage_servers"])
    return cfg
