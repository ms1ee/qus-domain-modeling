"""Shared paths, default configuration and JSON helpers."""

import copy
import json
import os
import shutil
import threading

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # src/
CONFIG_DIR = os.path.join(BASE_DIR, "config")
CLIENTS_DIR = os.path.join(BASE_DIR, "clients")
SERVERS_DIR = os.path.join(BASE_DIR, "servers")
LOGS_DIR = os.path.join(BASE_DIR, "logs")
TEMP_DIR = os.path.join(BASE_DIR, "temp")

SYSTEM_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")

SERVER_NAMES = ("server1", "server2")
PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
MAX_FILE_SIZE = 500 * 1024
BUSY_MESSAGE = "File is being written by another process. Please retry later."

DEFAULT_SYSTEM = {
    "storage_servers": list(SERVER_NAMES),
    "replicas": 2,
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": MAX_FILE_SIZE,
}

DEFAULT_USERS = {
    "users": {
        "user1": {"password": "password123"},
        "user2": {"password": "password234"},
        "user3": {"password": "password345"},
    }
}


def load_json(path, default):
    """Load JSON from path; return a copy of default if missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def save_json(path, data):
    """Atomically write JSON data to path."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, sort_keys=True)
    os.replace(tmp, path)


def load_system_config():
    config = copy.deepcopy(DEFAULT_SYSTEM)
    stored = load_json(SYSTEM_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config


def load_users():
    data = load_json(USERS_FILE, DEFAULT_USERS)
    users = data.get("users") if isinstance(data, dict) else None
    return users if isinstance(users, dict) else {}


def ensure_layout():
    """Create required directory structure and default configuration files."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for server in SERVER_NAMES:
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)
    if not os.path.isfile(SYSTEM_FILE):
        save_json(SYSTEM_FILE, DEFAULT_SYSTEM)
    if not os.path.isfile(USERS_FILE):
        save_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(PERMISSIONS_FILE):
        save_json(PERMISSIONS_FILE, {})


def clear_directory(path):
    """Delete all contents of a directory but keep the directory itself."""
    if not os.path.isdir(path):
        return
    for entry in os.listdir(path):
        full = os.path.join(path, entry)
        if os.path.isdir(full) and not os.path.islink(full):
            shutil.rmtree(full, ignore_errors=True)
        else:
            try:
                os.remove(full)
            except OSError:
                pass
