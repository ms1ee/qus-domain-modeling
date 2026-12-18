"""File system locations used by the distributed file system.

All system directories live under src/ regardless of the working directory.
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

SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
FILE_INDEX_FILE = os.path.join(TEMP_DIR, "file_index.json")

SERVER_NAMES = ("server1", "server2")


def server_root(server):
    """Root directory of a storage server."""
    return os.path.join(SERVERS_DIR, server)


def client_cache_dir(client_id):
    """Local cache directory of a client: clients/<client_id>/cache/."""
    return os.path.join(CLIENTS_DIR, client_id, "cache")


def ensure_base_dirs():
    """Create the mandatory directory structure."""
    directories = [
        CONFIG_DIR,
        CLIENTS_DIR,
        SERVERS_DIR,
        LOGS_DIR,
        TEMP_DIR,
        LOCKS_DIR,
    ]
    directories.extend(server_root(server) for server in SERVER_NAMES)
    for directory in directories:
        os.makedirs(directory, exist_ok=True)
