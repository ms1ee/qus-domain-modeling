"""Well-known directories and files of the distributed file system.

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
METADATA_DIR = os.path.join(SERVERS_DIR, "metadata")

SERVER_NAMES = ("server1", "server2")

SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
FILE_INDEX_FILE = os.path.join(METADATA_DIR, "file_index.json")
PERMISSIONS_FILE = os.path.join(METADATA_DIR, "permissions.json")
OPERATION_LOG_FILE = os.path.join(LOGS_DIR, "operations.log")


def ensure_layout():
    """Create the required directory structure if it is missing."""
    directories = [CONFIG_DIR, CLIENTS_DIR, LOGS_DIR, TEMP_DIR, METADATA_DIR]
    directories += [os.path.join(SERVERS_DIR, name) for name in SERVER_NAMES]
    for directory in directories:
        os.makedirs(directory, exist_ok=True)


def server_root(server):
    """Root directory of one storage server."""
    return os.path.join(SERVERS_DIR, server)


def client_cache_dir(client_id):
    """Local cache directory of one client: clients/client_{id}/cache."""
    return os.path.join(CLIENTS_DIR, f"client_{client_id}", "cache")


def client_cache_dirs():
    """All existing client cache directories."""
    if not os.path.isdir(CLIENTS_DIR):
        return []
    result = []
    for name in os.listdir(CLIENTS_DIR):
        candidate = os.path.join(CLIENTS_DIR, name, "cache")
        if name.startswith("client_") and os.path.isdir(candidate):
            result.append(candidate)
    return result
