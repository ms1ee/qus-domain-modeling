"""Filesystem layout constants. All system directories live under src/."""

import os

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_CONFIG_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_CONFIG_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
INDEX_FILE = os.path.join(SERVERS_DIR, "file_index.json")

SERVER_NAMES = ("server1", "server2")

# Creating a file with this name inside a storage server directory simulates
# a failed storage node.
FAILURE_MARKER = "FAILED"


def ensure_base_dirs():
    """Create the fixed directory structure (idempotent)."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for name in SERVER_NAMES:
        os.makedirs(server_path(name), exist_ok=True)


def server_path(server_name):
    """Root directory of a storage server."""
    return os.path.join(SERVERS_DIR, server_name)


def client_cache_dir(client_id):
    """Local cache directory of a client process."""
    return os.path.join(CLIENTS_DIR, f"client_{client_id}", "cache")
