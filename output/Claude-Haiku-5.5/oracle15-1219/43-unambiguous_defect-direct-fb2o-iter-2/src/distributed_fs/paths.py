"""Path constants, default configuration and low-level JSON helpers.

All system directories live under src/ regardless of the working directory.
"""

import copy
import json
import os
import tempfile

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
SERVER_NAMES = ("server1", "server2")
OPERATION_TIMEOUT = 30  # seconds; lock files older than this are released

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(SERVER_NAMES),
    "max_clients": 3,
    "cache_size": 10,
    "operation_timeout": OPERATION_TIMEOUT,
    "max_file_size": 512000,
    "replicas": 2,
}


def ensure_dir(path):
    os.makedirs(path, exist_ok=True)


def ensure_base_dirs():
    """Create the required directory structure (idempotent)."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        ensure_dir(directory)
    for server in SERVER_NAMES:
        ensure_dir(os.path.join(SERVERS_DIR, server))


def ensure_default_configs():
    """Write default configuration files when they are missing."""
    ensure_dir(CONFIG_DIR)
    if not os.path.exists(USERS_FILE):
        write_json(USERS_FILE, {"users": copy.deepcopy(DEFAULT_USERS)})
    if not os.path.exists(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, copy.deepcopy(DEFAULT_SYSTEM_CONFIG))
    if not os.path.exists(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def read_json(path, default):
    """Read a JSON file, returning a copy of *default* if it is missing or broken."""
    if not os.path.exists(path):
        return copy.deepcopy(default)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    atomic_write_bytes(path, json.dumps(data, indent=2, sort_keys=True).encode("utf-8"))


def atomic_write_bytes(path, data):
    """Write bytes to *path* atomically (temp file + os.replace)."""
    directory = os.path.dirname(path)
    ensure_dir(directory)
    fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".tmp_", suffix=".part")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(tmp_path, path)
    except BaseException:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise
