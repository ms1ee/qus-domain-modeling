"""Shared paths, constants and JSON helpers for the distributed file system."""

import json
import os
import tempfile


class DFSError(Exception):
    """Raised when an operation fails; the message is shown to the user."""

    def __init__(self, message, code=1):
        super().__init__(message)
        self.message = message
        self.code = code

    def __str__(self):
        return self.message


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
LOG_FILE = os.path.join(LOGS_DIR, "operations.log")

SERVER_NAMES = ("server1", "server2")
REPLICA_COUNT = 2
PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
DEFAULT_PERMISSION = "private"
DEFAULT_OPERATION_TIMEOUT = 30

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM = {
    "storage_servers": list(SERVER_NAMES),
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": DEFAULT_OPERATION_TIMEOUT,
    "max_file_size": 512000,
}


def ensure_layout():
    """Create the required directory structure (servers/server1 and servers/server2 included)."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR, LOCKS_DIR):
        os.makedirs(directory, exist_ok=True)
    for server in SERVER_NAMES:
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)


def read_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def write_json(path, data):
    """Atomically write JSON data to path."""
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=directory, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(tmp_path, path)
    except BaseException:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise


def ensure_default_config():
    """Make sure the directory layout and default configuration files exist."""
    ensure_layout()
    if not os.path.exists(USERS_FILE):
        write_json(USERS_FILE, {"users": {name: {"password": pw} for name, pw in DEFAULT_USERS.items()}})
    if not os.path.exists(SYSTEM_FILE):
        write_json(SYSTEM_FILE, DEFAULT_SYSTEM)
    if not os.path.exists(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def load_users():
    """Return a mapping of username -> password from config/users.json."""
    data = read_json(USERS_FILE, {})
    section = data.get("users", {}) if isinstance(data, dict) else {}
    users = {}
    if isinstance(section, dict):
        for name, info in section.items():
            password = info.get("password", "") if isinstance(info, dict) else info
            users[str(name)] = str(password)
    return users or dict(DEFAULT_USERS)


def load_system_config():
    """Return system parameters merged with defaults. Includes key 'cache_size'."""
    config = dict(DEFAULT_SYSTEM)
    data = read_json(SYSTEM_FILE, {})
    if isinstance(data, dict):
        config.update(data)
    config["storage_servers"] = list(config["storage_servers"])
    for key in ("max_clients", "cache_size", "operation_timeout", "max_file_size"):
        config[key] = int(config[key])
    return config
