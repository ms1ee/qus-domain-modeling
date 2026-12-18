"""Shared paths, default configuration and JSON helpers."""

import copy
import json
import os
import threading
import time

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
LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
INDEX_FILE = os.path.join(SERVERS_DIR, "index.json")

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
    "replicas": 2,
}


def load_json(path, default):
    """Load JSON from path; return a deep copy of default if missing or invalid."""
    for attempt in range(3):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except FileNotFoundError:
            break
        except (OSError, ValueError):
            if attempt < 2:
                time.sleep(0.02)
    return copy.deepcopy(default)


def save_json(path, data):
    """Atomically write data as JSON (temp file + replace)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = "%s.%d.%d.tmp" % (path, os.getpid(), threading.get_ident())
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, sort_keys=True)
    for _ in range(4):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            time.sleep(0.02)
    os.replace(tmp, path)


def load_system_config():
    """Return the system configuration merged over the defaults."""
    config = copy.deepcopy(DEFAULT_SYSTEM)
    stored = load_json(SYSTEM_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config


def load_users():
    """Return the username -> password mapping from config/users.json."""
    users = load_json(USERS_FILE, DEFAULT_USERS)
    return users if isinstance(users, dict) else dict(DEFAULT_USERS)


def ensure_config_files():
    """Create default configuration files if they do not exist."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(USERS_FILE):
        save_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(SYSTEM_FILE):
        save_json(SYSTEM_FILE, DEFAULT_SYSTEM)


def ensure_directories():
    """Create every required directory, including the storage server folders."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR, LOCKS_DIR):
        os.makedirs(directory, exist_ok=True)
    ensure_config_files()
    for server in load_system_config()["storage_servers"]:
        os.makedirs(os.path.join(SERVERS_DIR, str(server)), exist_ok=True)
