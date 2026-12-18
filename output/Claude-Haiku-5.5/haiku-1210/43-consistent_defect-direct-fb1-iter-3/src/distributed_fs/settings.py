"""Paths, default configuration and configuration loading."""

import os
import shutil

from distributed_fs.jsonstore import read_json, write_json_atomic

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
SESSIONS_LOCK = os.path.join(TEMP_DIR, "sessions.lock")
INDEX_FILE = os.path.join(SERVERS_DIR, "file_index.json")
INDEX_LOCK = os.path.join(TEMP_DIR, "file_index.lock")
OPERATIONS_LOG = os.path.join(LOGS_DIR, "operations.log")
SYSTEM_LOG = os.path.join(LOGS_DIR, "system.log")

# Two storage servers, each holding a full replica of every file (two replicas).
DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 512000,
}

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}


def initialize_system():
    """Create required directories and default configuration files if missing."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json_atomic(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(USERS_FILE):
        write_json_atomic(USERS_FILE, DEFAULT_USERS)
    names = list(DEFAULT_SYSTEM_CONFIG["storage_servers"]) + list(
        load_system_config().get("storage_servers", [])
    )
    for name in dict.fromkeys(names):
        os.makedirs(os.path.join(SERVERS_DIR, name), exist_ok=True)


def load_system_config():
    config = dict(DEFAULT_SYSTEM_CONFIG)
    loaded = read_json(SYSTEM_CONFIG_FILE, dict)
    if isinstance(loaded, dict):
        config.update(loaded)
    return config


def load_users():
    """Return a mapping of username to password from the user configuration."""
    data = read_json(USERS_FILE, dict)
    if not isinstance(data, dict) or not data:
        data = DEFAULT_USERS
    users = {}
    for name, info in data.items():
        if isinstance(info, dict) and "password" in info:
            users[name] = str(info["password"])
    return users


def clear_directory(path):
    """Delete every entry inside path but keep path itself."""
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
