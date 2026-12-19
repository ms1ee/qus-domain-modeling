"""Paths, default configuration and JSON persistence helpers."""

import copy
import json
import os
import shutil
import uuid

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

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
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")

# Fixed storage server layout.
STORAGE_SERVERS = ("server1", "server2")

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "storage_server_count": 2,
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
    "total_disk_limit": 100 * 1024 * 1024,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}


def read_json(path, default=None):
    """Read a JSON file; return a copy of ``default`` if missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    """Atomically write ``data`` as JSON to ``path``."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{uuid.uuid4().hex}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    os.replace(tmp_path, path)


def load_system_config():
    """Return the effective system configuration dictionary."""
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    config.update(read_json(SYSTEM_CONFIG_FILE, {}) or {})
    config["storage_servers"] = list(STORAGE_SERVERS)
    config["storage_server_count"] = len(STORAGE_SERVERS)
    return config


def ensure_layout():
    """Create the directory structure and default configuration if missing."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for server in STORAGE_SERVERS:
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(USERS_FILE):
        write_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def init_system():
    """Initialize the system directory structure and configuration."""
    ensure_layout()


def cleanup_system():
    """Delete user data (servers/, clients/, logs/ contents); keep config/."""
    for base in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
        if not os.path.isdir(base):
            continue
        for name in os.listdir(base):
            path = os.path.join(base, name)
            if os.path.isdir(path) and not os.path.islink(path):
                shutil.rmtree(path, ignore_errors=True)
            else:
                try:
                    os.remove(path)
                except OSError:
                    pass
    write_json(SESSIONS_FILE, {})
    ensure_layout()
