"""Filesystem locations used by the distributed file system.

All system directories live under src/, regardless of the working directory.
"""

import os

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
FILE_INDEX_FILE = os.path.join(SERVERS_DIR, "file_index.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
SYSTEM_LOG_FILE = os.path.join(LOGS_DIR, "system.log")
OPERATIONS_LOG_FILE = os.path.join(LOGS_DIR, "operations.log")

DEFAULT_SERVER_NAMES = ("server1", "server2")


def server_dir(server_name):
    """Return the directory of a storage server."""
    return os.path.join(SERVERS_DIR, server_name)


def client_dir(client_id):
    """Return the directory holding a client's cache and temporary data."""
    return os.path.join(CLIENTS_DIR, client_id)


def ensure_directories(server_names=DEFAULT_SERVER_NAMES):
    """Create the system directory structure, including storage server folders."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for name in server_names:
        os.makedirs(server_dir(name), exist_ok=True)
