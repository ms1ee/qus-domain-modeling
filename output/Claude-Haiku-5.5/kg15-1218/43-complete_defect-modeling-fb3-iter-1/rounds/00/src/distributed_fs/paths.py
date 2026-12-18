"""File system locations and constants shared by all modules."""

import copy
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")

SERVER_NAMES = ("server1", "server2")
PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
MAX_FILE_SIZE = 500 * 1024
DEFAULT_OPERATION_TIMEOUT = 30

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(SERVER_NAMES),
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": DEFAULT_OPERATION_TIMEOUT,
}


def ensure_base_dirs():
    """Create the system directory structure if it is missing."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for name in SERVER_NAMES:
        os.makedirs(os.path.join(SERVERS_DIR, name), exist_ok=True)


def default_system_config():
    return copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
