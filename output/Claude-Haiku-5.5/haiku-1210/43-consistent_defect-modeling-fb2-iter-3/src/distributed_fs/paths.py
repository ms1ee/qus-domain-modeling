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

SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system_config.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")

OPERATIONS_LOG = os.path.join(LOGS_DIR, "operations.log")
SYSTEM_LOG = os.path.join(LOGS_DIR, "system.log")

SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
FILE_INDEX_FILE = os.path.join(SERVERS_DIR, "file_index.json")

DEFAULT_SERVER_IDS = ("server1", "server2")


def ensure_layout():
    """Create the required directory structure if it does not exist."""
    directories = [CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR]
    directories.extend(os.path.join(SERVERS_DIR, sid) for sid in DEFAULT_SERVER_IDS)
    for directory in directories:
        os.makedirs(directory, exist_ok=True)
