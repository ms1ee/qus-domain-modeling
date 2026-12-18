"""Shared paths, default configuration and JSON helpers."""

import copy
import hashlib
import json
import os
import tempfile
import time

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_CONFIG_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
SESSION_LOCK_FILE = os.path.join(TEMP_DIR, "sessions.lock")
INDEX_LOCK_FILE = os.path.join(TEMP_DIR, "index.lock")
QUEUE_LOCK_FILE = os.path.join(TEMP_DIR, "queue.lock")
SYSTEM_LOG_FILE = os.path.join(LOGS_DIR, "system.log")
OPERATIONS_LOG_FILE = os.path.join(LOGS_DIR, "operations.log")

DEFAULT_SERVERS = ["server1", "server2"]
DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(DEFAULT_SERVERS),
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 60,
    "max_file_size": 512000,
}
DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}


def hash_password(password):
    """Return the SHA-256 hex digest of a password (legacy format support)."""
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def ensure_directories(extra_servers=None):
    """Create the required directory structure (idempotent)."""
    servers = list(DEFAULT_SERVERS)
    for name in extra_servers or []:
        if name not in servers:
            servers.append(name)
    for path in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(path, exist_ok=True)
    for name in servers:
        os.makedirs(os.path.join(SERVERS_DIR, name), exist_ok=True)


def ensure_default_configs():
    """Write default configuration files when they are missing."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(USERS_CONFIG_FILE):
        users = {name: {"password": pw} for name, pw in DEFAULT_USERS.items()}
        write_json(USERS_CONFIG_FILE, {"users": users})
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def load_system_config():
    """Load system configuration, falling back to defaults for missing keys."""
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    config.update(read_json(SYSTEM_CONFIG_FILE, {}))
    return config


def read_json(path, default):
    """Read a JSON file, returning a copy of ``default`` if it is unavailable."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    """Atomically write JSON data to ``path``."""
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".tmp_", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
        for attempt in range(20):
            try:
                os.replace(tmp_path, path)
                return
            except PermissionError:
                if attempt == 19:
                    raise
                time.sleep(0.05)
    except BaseException:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except OSError:
            pass
        raise
