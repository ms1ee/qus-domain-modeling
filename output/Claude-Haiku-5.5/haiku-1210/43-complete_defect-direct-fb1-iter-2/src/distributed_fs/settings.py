"""Paths, constants and default configuration.

All system directories live under src/ regardless of the working directory.
"""

import os
import re

from distributed_fs import jsonstore

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(PACKAGE_DIR)  # src/

CONFIG_DIR = os.path.join(BASE_DIR, "config")
CLIENTS_DIR = os.path.join(BASE_DIR, "clients")
SERVERS_DIR = os.path.join(BASE_DIR, "servers")
LOGS_DIR = os.path.join(BASE_DIR, "logs")
TEMP_DIR = os.path.join(BASE_DIR, "temp")

SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")
OPERATION_LOG = os.path.join(LOGS_DIR, "operations.log")

SERVER_NAMES = ("server1", "server2")
REPLICA_COUNT = 2
PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
DEFAULT_PERMISSION = "private"
FILE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
    "max_total_storage": 100 * 1024 * 1024,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}


def is_valid_file_name(name):
    """Return True if ``name`` is an acceptable plain file name."""
    return bool(name) and FILE_NAME_RE.match(name) is not None


def ensure_dirs():
    """Create the required directory structure (idempotent)."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for server in SERVER_NAMES:
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)


def ensure_default_configs():
    """Create default configuration files if they are missing."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        jsonstore.write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(USERS_FILE):
        jsonstore.write_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(PERMISSIONS_FILE):
        jsonstore.write_json(PERMISSIONS_FILE, {})


def load_system_config():
    """Return the system configuration merged with defaults."""
    config = dict(DEFAULT_SYSTEM_CONFIG)
    loaded = jsonstore.read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(loaded, dict):
        config.update(loaded)
    return config


def load_users():
    """Return a mapping of username -> password from config/users.json."""
    users = jsonstore.read_json(USERS_FILE, None)
    if not isinstance(users, dict):
        return dict(DEFAULT_USERS)
    return {str(key): str(value) for key, value in users.items()}
