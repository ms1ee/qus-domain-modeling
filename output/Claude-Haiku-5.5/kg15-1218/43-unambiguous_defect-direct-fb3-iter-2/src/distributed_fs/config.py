"""Paths, constants and default configuration for the distributed file system."""

import json
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
FILE_META_FILE = os.path.join(CONFIG_DIR, "file_meta.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
STORAGE_SERVERS = ("server1", "server2")

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM = {
    "storage_servers": list(STORAGE_SERVERS),
    "replica_count": 2,
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
}

MAX_NAME_LENGTH = 100
LOCK_WAIT_SECONDS = 1.0
BUSY_MESSAGE = "File is being written by another process, please retry later."


def _create_default(path, data):
    """Create a JSON file atomically if it does not exist yet."""
    if os.path.exists(path):
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, sort_keys=True)
    try:
        os.link(tmp, path)
    except FileExistsError:
        pass
    except OSError:
        if not os.path.exists(path):
            os.replace(tmp, path)
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


def ensure_layout():
    """Create the directory structure and default configuration files if missing."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for server in STORAGE_SERVERS:
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)
    _create_default(USERS_FILE, DEFAULT_USERS)
    _create_default(SYSTEM_FILE, DEFAULT_SYSTEM)
    _create_default(PERMISSIONS_FILE, {})
    _create_default(FILE_META_FILE, {})
