"""Filesystem layout constants for the distributed file system.

All system directories live under src/, regardless of the current working directory.
"""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

OPERATION_LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
VERSIONS_FILE = os.path.join(TEMP_DIR, "file_versions.json")

SERVER_NAMES = ("server1", "server2")


def server_root(server_name):
    """Root directory of a storage server."""
    return os.path.join(SERVERS_DIR, server_name)


def client_root(pid):
    """Root directory of a client process."""
    return os.path.join(CLIENTS_DIR, f"client_{pid}")


def client_cache_dir(pid):
    """Local cache directory of a client process."""
    return os.path.join(client_root(pid), "cache")


def ensure_directories():
    """Create the system directory structure if it does not exist."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for name in SERVER_NAMES:
        os.makedirs(server_root(name), exist_ok=True)
