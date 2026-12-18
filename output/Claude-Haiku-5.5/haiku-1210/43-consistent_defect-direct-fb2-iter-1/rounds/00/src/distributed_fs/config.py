"""Paths, default settings and JSON helpers shared by all modules."""

import copy
import json
import os
import shutil
import threading

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
CATALOG_FILE = os.path.join(SERVERS_DIR, "catalog.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")

SERVER_NAMES = ["server1", "server2"]
MAX_FILE_SIZE = 500 * 1024

DEFAULT_SYSTEM_CONFIG = {
    "servers": list(SERVER_NAMES),
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 60,
    "lock_timeout": 2,
    "max_file_size": MAX_FILE_SIZE,
    "replicas": 2,
}

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}


def ensure_directories():
    """Create the directory layout (clients/, servers/, config/, logs/, temp/)."""
    for path in (CONFIG_DIR, CLIENTS_DIR, LOGS_DIR, TEMP_DIR, SERVERS_DIR):
        os.makedirs(path, exist_ok=True)
    for server in SERVER_NAMES:
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)


def load_json(path, default):
    """Load JSON from path; return a copy of default when missing or invalid."""
    if not os.path.exists(path):
        return copy.deepcopy(default)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def save_json(path, data):
    """Atomically write data as JSON to path."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = "%s.%d.%d.tmp" % (path, os.getpid(), threading.get_ident())
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    os.replace(tmp_path, path)


def ensure_config():
    """Create directories and default configuration files when missing."""
    ensure_directories()
    if not os.path.exists(SYSTEM_CONFIG_FILE):
        save_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.exists(USERS_FILE):
        save_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.exists(PERMISSIONS_FILE):
        save_json(PERMISSIONS_FILE, {})


def load_system_config():
    """Return the system configuration merged over the defaults."""
    cfg = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = load_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        cfg.update(stored)
    return cfg


def load_users():
    """Return a mapping of username to password from the user configuration."""
    data = load_json(USERS_FILE, DEFAULT_USERS)
    users = {}
    if isinstance(data, dict):
        for name, value in data.items():
            password = value.get("password") if isinstance(value, dict) else value
            if isinstance(password, str):
                users[name] = password
    return users


def clear_directory(path):
    """Delete all entries inside path, keeping path itself."""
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
