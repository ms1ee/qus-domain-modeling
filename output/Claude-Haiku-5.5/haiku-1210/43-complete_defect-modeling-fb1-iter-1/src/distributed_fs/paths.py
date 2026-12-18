"""Filesystem layout used by the distributed file system.

All system directories live under src/ regardless of the current working directory.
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
QUEUE_DIR = os.path.join(TEMP_DIR, "queue")

SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_CONFIG_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")

SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
OPERATION_LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
INDEX_FILE = os.path.join(SERVERS_DIR, "index.json")

STORAGE_SERVERS = ("server1", "server2")


def server_dir(server_name):
    """Return the root directory of a storage server."""
    return os.path.join(SERVERS_DIR, server_name)
