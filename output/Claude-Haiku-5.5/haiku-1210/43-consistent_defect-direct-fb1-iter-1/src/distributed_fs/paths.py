"""Project directory layout and default configuration."""

import copy
import os

from distributed_fs.fsutils import load_json, save_json

# src/ directory (parent of this package), independent of the working directory.
SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
REGISTRY_FILE = os.path.join(CONFIG_DIR, "file_registry.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
SYSTEM_LOG = os.path.join(LOGS_DIR, "system.log")
OPERATIONS_LOG = os.path.join(LOGS_DIR, "operations.log")

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 60,
    "max_file_size": 512000,
}


def ensure_layout(server_names=None):
    """Create required directories and default configuration files if missing."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for name in (server_names or DEFAULT_SYSTEM_CONFIG["storage_servers"]):
        os.makedirs(os.path.join(SERVERS_DIR, name), exist_ok=True)
    if not os.path.isfile(USERS_FILE):
        save_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        save_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(REGISTRY_FILE):
        save_json(REGISTRY_FILE, {})


def load_system_config():
    """Return system configuration merged over defaults."""
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = load_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config
