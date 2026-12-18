"""Shared paths, default settings and small JSON helpers."""

import json
import os

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")
LOCKS_DIR = os.path.join(TEMP_DIR, "locks")
QUEUE_DIR = os.path.join(TEMP_DIR, "queue")

SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
VERSIONS_FILE = os.path.join(TEMP_DIR, "versions.json")
LOG_FILE = os.path.join(LOGS_DIR, "operations.log")

STORAGE_SERVERS = ("server1", "server2")
REPLICA_COUNT = 2
MAX_FILE_SIZE = 500 * 1024
PERMISSION_LEVELS = ("full", "writable", "readonly", "private")

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(STORAGE_SERVERS),
    "storage_server_count": len(STORAGE_SERVERS),
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": MAX_FILE_SIZE,
}

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}


def read_json(path, default):
    """Return parsed JSON from path, or default if missing or unreadable."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def write_json(path, data):
    """Atomically write data as JSON to path."""
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    tmp_path = os.path.join(directory, f".{os.path.basename(path)}.{os.getpid()}.tmp")
    try:
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
        os.replace(tmp_path, path)
    except OSError:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def ensure_layout():
    """Create the directory layout and default configuration files if they are missing."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, LOGS_DIR, TEMP_DIR, LOCKS_DIR, QUEUE_DIR):
        os.makedirs(directory, exist_ok=True)
    for server in STORAGE_SERVERS:
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(USERS_FILE):
        write_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def load_system_config():
    """Return the system configuration merged over the defaults."""
    merged = dict(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        merged.update(stored)
    return merged
