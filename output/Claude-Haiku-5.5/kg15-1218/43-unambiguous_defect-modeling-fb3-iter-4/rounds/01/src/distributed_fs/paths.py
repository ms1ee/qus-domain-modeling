"""Directory layout and well-known file locations for the distributed file system.

All system directories live under src/, regardless of the current working directory.
"""
import os

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")
LOCKS_DIR = os.path.join(TEMP_DIR, "locks")

OPERATION_LOG = os.path.join(LOGS_DIR, "operations.log")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")

SERVER_NAMES = ("server1", "server2")


def server_dir(name):
    """Return the directory of a storage server."""
    return os.path.join(SERVERS_DIR, name)


def ensure_layout():
    """Create all required system directories (idempotent)."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR, LOCKS_DIR):
        os.makedirs(directory, exist_ok=True)
    for name in SERVER_NAMES:
        os.makedirs(server_dir(name), exist_ok=True)
