"""Paths and default configuration for the simplified distributed file system.

All system directories live under src/, regardless of the current working directory.
"""
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # .../src

CONFIG_DIR = os.path.join(BASE_DIR, "config")
CLIENTS_DIR = os.path.join(BASE_DIR, "clients")
SERVERS_DIR = os.path.join(BASE_DIR, "servers")
LOGS_DIR = os.path.join(BASE_DIR, "logs")
TEMP_DIR = os.path.join(BASE_DIR, "temp")
LOCK_DIR = os.path.join(TEMP_DIR, "locks")
# Operation queue files are written directly into temp/ and kept after completion.
QUEUE_DIR = TEMP_DIR

LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
METADATA_FILE = os.path.join(CONFIG_DIR, "file_metadata.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")

FIXED_SERVERS = ("server1", "server2")
PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
DEFAULT_PERMISSION = "private"

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}

DEFAULT_SYSTEM = {
    "server_list": list(FIXED_SERVERS),
    "max_clients": 3,
    "cache_size": 5,               # maximum number of cached files per client
    "operation_timeout": 30,       # seconds before a lock is considered stale
    "max_file_size": 500 * 1024,   # bytes
    "storage_limit_mb": 100,
}


def ensure_directories():
    """Create the required directory structure if it does not exist."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR,
                      TEMP_DIR, LOCK_DIR):
        os.makedirs(directory, exist_ok=True)
    for server in FIXED_SERVERS:
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)
