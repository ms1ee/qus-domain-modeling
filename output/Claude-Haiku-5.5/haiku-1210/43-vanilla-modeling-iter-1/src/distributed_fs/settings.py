"""Paths, default configuration and shared helpers for the file system."""

import json
import os
import re

from distributed_fs.errors import FileSystemError

# src/ directory (this file lives in src/distributed_fs/)
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CONFIG_DIR = os.path.join(BASE_DIR, "config")
CLIENTS_DIR = os.path.join(BASE_DIR, "clients")
SERVERS_DIR = os.path.join(BASE_DIR, "servers")
LOGS_DIR = os.path.join(BASE_DIR, "logs")
TEMP_DIR = os.path.join(BASE_DIR, "temp")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
STORAGE_SERVERS = ("server1", "server2")
REPLICA_COUNT = 2

OPERATION_TIMEOUT = 30
MAX_CLIENTS = 3
CACHE_SIZE = 5
MAX_FILE_SIZE = 500 * 1024

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(STORAGE_SERVERS),
    "max_clients": MAX_CLIENTS,
    "cache_size": CACHE_SIZE,
    "operation_timeout": OPERATION_TIMEOUT,
    "max_file_size": MAX_FILE_SIZE,
    "replica_count": REPLICA_COUNT,
}

_FILE_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")


def validate_file_name(name):
    """Raise FileSystemError when the file name is not safe to use."""
    if not _FILE_NAME_RE.fullmatch(name or ""):
        raise FileSystemError(
            "Invalid file name. Use letters, digits, '.', '_' or '-' "
            "(max 100 characters, must start with a letter or digit)."
        )


def file_id_for(owner, file_name):
    """Unique file identifier in the form {owner_id}_{file_name}."""
    return f"{owner}_{file_name}"


def ensure_directories():
    """Create the fixed directory structure."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for server in STORAGE_SERVERS:
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)


def write_json_atomic(path, data):
    """Write JSON to a temporary file and atomically replace the target."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
    os.replace(tmp_path, path)


def read_json(path, default):
    """Read JSON from a file, returning default if missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def ensure_environment():
    """Create directories and default configuration files when missing."""
    ensure_directories()
    if not os.path.exists(USERS_FILE):
        users = {name: {"password": pwd} for name, pwd in DEFAULT_USERS.items()}
        write_json_atomic(USERS_FILE, {"users": users})
    if not os.path.exists(SYSTEM_CONFIG_FILE):
        write_json_atomic(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)


def load_users():
    """Return a mapping of username -> {"password": ...}."""
    data = read_json(USERS_FILE, {})
    if not isinstance(data, dict):
        return {}
    users = data.get("users", {})
    return users if isinstance(users, dict) else {}


def load_system_config():
    """Return the effective system configuration dictionary."""
    config = dict(DEFAULT_SYSTEM_CONFIG)
    data = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(data, dict):
        config.update(data)
    # The storage server layout is fixed to two server directories.
    config["storage_servers"] = list(STORAGE_SERVERS)
    config["replica_count"] = REPLICA_COUNT
    config["cache_size"] = int(config.get("cache_size", CACHE_SIZE))
    config["max_clients"] = int(config.get("max_clients", MAX_CLIENTS))
    config["operation_timeout"] = int(config.get("operation_timeout", OPERATION_TIMEOUT))
    config["max_file_size"] = int(config.get("max_file_size", MAX_FILE_SIZE))
    return config
