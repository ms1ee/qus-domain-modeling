"""Filesystem layout constants for the distributed file system.

All system directories live under the src/ directory, regardless of the
current working directory.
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
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
OPERATION_LOG_FILE = os.path.join(LOGS_DIR, "operations.log")

STORAGE_SERVERS = ("server1", "server2")


def server_dir(server_id):
    """Return the root directory of a storage server."""
    return os.path.join(SERVERS_DIR, server_id)


def client_cache_dir(client_id):
    """Return the cache directory for a client identifier."""
    return os.path.join(CLIENTS_DIR, client_id, "cache")
