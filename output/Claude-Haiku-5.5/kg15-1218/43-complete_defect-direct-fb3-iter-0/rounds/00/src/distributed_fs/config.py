"""Paths, defaults and JSON helpers shared by all modules."""

import copy
import json
import os

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
METADATA_FILE = os.path.join(CONFIG_DIR, "file_metadata.json")
LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
SERVER_NAMES = ("server1", "server2")
REPLICA_COUNT = 2

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}

DEFAULT_SYSTEM = {
    "storage_servers": list(SERVER_NAMES),
    "max_clients": 3,
    "cache_size": 5,              # maximum number of cached files per client
    "operation_timeout": 30,      # seconds
    "max_file_size": 500 * 1024,  # bytes
}


def read_json(path, default):
    """Read a JSON file, returning a copy of ``default`` if unreadable."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    """Atomically write ``data`` as JSON to ``path``."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = "{}.{}.tmp".format(path, os.getpid())
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    os.replace(tmp_path, path)


def ensure_directories():
    """Create the fixed directory layout (idempotent)."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for server in SERVER_NAMES:
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)


def ensure_config_files():
    """Create default configuration and data files when missing."""
    if not os.path.isfile(USERS_FILE):
        write_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(SYSTEM_FILE):
        write_json(SYSTEM_FILE, DEFAULT_SYSTEM)
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})
    if not os.path.isfile(METADATA_FILE):
        write_json(METADATA_FILE, {})


def load_system_config():
    """Return the system configuration merged over the defaults."""
    cfg = copy.deepcopy(DEFAULT_SYSTEM)
    stored = read_json(SYSTEM_FILE, {})
    if isinstance(stored, dict):
        cfg.update(stored)
    cfg["max_clients"] = int(cfg["max_clients"])
    cfg["cache_size"] = int(cfg["cache_size"])
    cfg["operation_timeout"] = float(cfg["operation_timeout"])
    cfg["max_file_size"] = int(cfg["max_file_size"])
    cfg["storage_servers"] = list(cfg["storage_servers"])
    return cfg
