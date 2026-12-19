"""Paths, defaults and configuration helpers for the distributed file system."""

import copy
import os

from distributed_fs.shared_json import read_json, write_json

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")
LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
VERSIONS_FILE = os.path.join(TEMP_DIR, "file_versions.json")

SERVER_NAMES = ("server1", "server2")

FULL = "full"
WRITABLE = "writable"
READONLY = "readonly"
PRIVATE = "private"
PERMISSION_LEVELS = (FULL, WRITABLE, READONLY, PRIVATE)
DEFAULT_PERMISSION = PRIVATE

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(SERVER_NAMES),
    "replicas": 2,
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}


def ensure_directories():
    """Create the required directory structure if it does not exist."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for server in SERVER_NAMES:
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)


def ensure_default_configs():
    """Write default configuration files that are missing."""
    ensure_directories()
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(USERS_FILE):
        write_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def load_system_config():
    """Return the system configuration merged with defaults."""
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config


def load_users():
    """Return a mapping of username to password."""
    users = read_json(USERS_FILE, DEFAULT_USERS)
    return users if isinstance(users, dict) else dict(DEFAULT_USERS)
