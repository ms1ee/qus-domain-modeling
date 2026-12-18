"""Shared filesystem locations, default configuration and JSON helpers."""

import copy
import json
import os
import time

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
FILE_INDEX_FILE = os.path.join(SERVERS_DIR, "file_index.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
LOG_FILE = os.path.join(LOGS_DIR, "operations.log")

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM = {
    "storage_servers": ["server1", "server2"],
    "replicas": 2,
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
}


def ensure_directories():
    """Create all system directories if they do not exist."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for server in DEFAULT_SYSTEM["storage_servers"]:
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)


def ensure_default_configs():
    """Write default configuration files when they are missing."""
    if not os.path.exists(USERS_FILE):
        write_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.exists(SYSTEM_FILE):
        write_json(SYSTEM_FILE, DEFAULT_SYSTEM)
    if not os.path.exists(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def load_system_config():
    """Return the system configuration merged over the defaults."""
    config = copy.deepcopy(DEFAULT_SYSTEM)
    stored = read_json(SYSTEM_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config


def read_json(path, default):
    """Read a JSON file, returning a copy of default if it is missing or broken."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    """Atomically write data as JSON to path."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    for _ in range(10):
        try:
            os.replace(tmp_path, path)
            return
        except PermissionError:
            time.sleep(0.05)
    os.replace(tmp_path, path)
