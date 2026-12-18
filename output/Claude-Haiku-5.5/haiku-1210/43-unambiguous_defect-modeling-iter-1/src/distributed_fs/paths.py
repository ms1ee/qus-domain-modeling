"""Filesystem layout constants and directory helpers.

All system directories live under src/, regardless of the working directory.
"""

import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

SERVER_NAMES = ("server1", "server2")

SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
OPERATION_LOG_FILE = os.path.join(LOGS_DIR, "operations.log")


def ensure_base_dirs():
    """Create the required directory skeleton if it does not exist."""
    dirs = [CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR]
    dirs += [os.path.join(SERVERS_DIR, name) for name in SERVER_NAMES]
    for path in dirs:
        os.makedirs(path, exist_ok=True)


def current_client_id():
    """Client identifier derived from the current process ID."""
    return f"client_{os.getpid()}"


def client_cache_dir(client_id):
    """Local cache directory for a client: clients/<client_id>/cache."""
    return os.path.join(CLIENTS_DIR, client_id, "cache")
