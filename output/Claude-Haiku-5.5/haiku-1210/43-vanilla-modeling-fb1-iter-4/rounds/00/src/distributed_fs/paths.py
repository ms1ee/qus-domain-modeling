"""Filesystem locations used by the distributed file system.

All system directories live under src/, independent of the working directory.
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
LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
VERSIONS_FILE = os.path.join(TEMP_DIR, "file_versions.json")

SERVER_NAMES = ("server1", "server2")


def server_dir(server_name):
    """Return the directory of a storage server."""
    return os.path.join(SERVERS_DIR, server_name)


def ensure_base_dirs():
    """Create the required directory structure if it does not exist."""
    directories = [CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR]
    directories.extend(server_dir(name) for name in SERVER_NAMES)
    for directory in directories:
        os.makedirs(directory, exist_ok=True)
