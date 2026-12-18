"""Paths, default settings, default users and configuration loading."""

import copy
import hashlib
import os

from distributed_fs.jsonstore import read_json, write_json_atomic

# All system directories live under src/, regardless of the working directory.
SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
FILE_INDEX_FILE = os.path.join(CONFIG_DIR, "file_index.json")
LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
SESSIONS_LOCK = os.path.join(TEMP_DIR, "sessions.lock")
META_LOCK = os.path.join(TEMP_DIR, "metadata.lock")

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
REPLICA_COUNT = 2
MAX_FILE_BYTES = 500 * 1024
DISK_LIMIT_BYTES = 100 * 1024 * 1024


def hash_password(password):
    """Return the SHA-256 hex digest of a password."""
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "lock_wait": 5,
    "max_file_size": MAX_FILE_BYTES,
    "disk_limit": DISK_LIMIT_BYTES,
}

DEFAULT_USERS = {
    "user1": {"password_hash": hash_password("password123")},
    "user2": {"password_hash": hash_password("password234")},
    "user3": {"password_hash": hash_password("password345")},
}


def load_system_config():
    """Return the system configuration, falling back to defaults for missing keys."""
    cfg = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    data = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(data, dict):
        cfg.update(data)
    return cfg


def load_users():
    """Return a mapping of username to password hash."""
    data = read_json(USERS_FILE, DEFAULT_USERS)
    users = {}
    if isinstance(data, dict):
        for name, info in data.items():
            if isinstance(info, dict):
                users[name] = info.get("password_hash", "")
    return users


def ensure_structure():
    """Create the directory structure and default configuration files if missing."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)

    if not os.path.exists(SYSTEM_CONFIG_FILE):
        write_json_atomic(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.exists(USERS_FILE):
        write_json_atomic(USERS_FILE, DEFAULT_USERS)
    for path, default in (
        (PERMISSIONS_FILE, {}),
        (FILE_INDEX_FILE, {}),
        (SESSIONS_FILE, {"sessions": {}}),
    ):
        if not os.path.exists(path):
            write_json_atomic(path, default)

    for server in load_system_config()["storage_servers"]:
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)
