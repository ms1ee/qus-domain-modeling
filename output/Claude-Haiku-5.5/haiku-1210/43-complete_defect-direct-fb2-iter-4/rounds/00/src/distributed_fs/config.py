"""Shared paths, default settings and small JSON helpers."""

import copy
import json
import os
import re
import time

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
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")

STORAGE_SERVERS = ["server1", "server2"]
REPLICA_COUNT = 2
# Creating this marker file inside servers/<name>/ simulates a failed storage node.
OFFLINE_MARKER = ".offline"
PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
FILE_NAME_PATTERN = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9._-]{0,127}$")
DEFAULT_OPERATION_TIMEOUT = 30

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(STORAGE_SERVERS),
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": DEFAULT_OPERATION_TIMEOUT,
    "max_file_size": 500 * 1024,
    "replica_count": REPLICA_COUNT,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}


def read_json(path, default):
    """Read a JSON file, returning a copy of default if it is missing or broken."""
    if not os.path.exists(path):
        return copy.deepcopy(default)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json_atomic(path, data):
    """Write JSON atomically (temporary file followed by rename)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.{time.time_ns()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    os.replace(tmp_path, path)


def load_system_config():
    """Return the system configuration merged with defaults."""
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        for key in config:
            if key in stored:
                config[key] = stored[key]
    config["storage_servers"] = list(STORAGE_SERVERS)
    return config


def ensure_layout():
    """Create required directories and default configuration files if absent."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for server in STORAGE_SERVERS:
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)
    if not os.path.exists(SYSTEM_CONFIG_FILE):
        write_json_atomic(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.exists(USERS_FILE):
        write_json_atomic(USERS_FILE, DEFAULT_USERS)
    if not os.path.exists(PERMISSIONS_FILE):
        write_json_atomic(PERMISSIONS_FILE, {})
