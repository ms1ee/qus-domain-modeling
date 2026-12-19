"""System paths, default configuration and JSON persistence helpers.

All system directories live under src/ regardless of the current working
directory.
"""

import json
import os
import threading
import time

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(BASE_DIR, "config")
CLIENTS_DIR = os.path.join(BASE_DIR, "clients")
SERVERS_DIR = os.path.join(BASE_DIR, "servers")
LOGS_DIR = os.path.join(BASE_DIR, "logs")
TEMP_DIR = os.path.join(BASE_DIR, "temp")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_FILE = os.path.join(CONFIG_DIR, "system.json")
FILE_INDEX_FILE = os.path.join(CONFIG_DIR, "file_index.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
OPERATIONS_LOG = os.path.join(LOGS_DIR, "operations.log")
SYSTEM_LOG = os.path.join(LOGS_DIR, "system.log")

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 60,
    "max_file_size": 512000,
}

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")


def read_json(path, default):
    """Read a JSON file, returning default if it is missing or unreadable."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(path, data):
    """Atomically write data as JSON (temporary file followed by os.replace)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, sort_keys=True)
    last_error = None
    for _ in range(10):
        try:
            os.replace(tmp, path)
            return
        except PermissionError as exc:  # Windows: target may be briefly open
            last_error = exc
            time.sleep(0.05)
    raise last_error


def load_system_config():
    """Return system configuration merged over the defaults."""
    cfg = dict(DEFAULT_SYSTEM)
    cfg.update(read_json(SYSTEM_FILE, {}))
    return cfg


def ensure_layout():
    """Create required directories and default configuration files."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    servers = set(DEFAULT_SYSTEM["storage_servers"]) | set(
        load_system_config()["storage_servers"]
    )
    for server in sorted(servers):
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)
    if not os.path.isfile(USERS_FILE):
        write_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(SYSTEM_FILE):
        write_json(SYSTEM_FILE, DEFAULT_SYSTEM)
    if not os.path.isfile(FILE_INDEX_FILE):
        write_json(FILE_INDEX_FILE, {})
