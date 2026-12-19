"""Filesystem layout constants for the distributed file system.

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
LOCK_DIR = os.path.join(TEMP_DIR, "locks")

LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")

STORAGE_SERVER_IDS = ("server1", "server2")


def server_dir(server_id):
    """Return the directory of a storage server."""
    return os.path.join(SERVERS_DIR, server_id)


def client_dir(client_id):
    """Return the directory holding a client's local data."""
    return os.path.join(CLIENTS_DIR, client_id)


def ensure_layout():
    """Create every required system directory if it does not exist."""
    directories = [
        CONFIG_DIR,
        CLIENTS_DIR,
        SERVERS_DIR,
        LOGS_DIR,
        TEMP_DIR,
        LOCK_DIR,
    ]
    directories.extend(server_dir(sid) for sid in STORAGE_SERVER_IDS)
    for directory in directories:
        os.makedirs(directory, exist_ok=True)
