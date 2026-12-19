"""File system layout used by the distributed file system.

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
LOCKS_DIR = os.path.join(TEMP_DIR, "locks")

LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
FILE_INDEX_FILE = os.path.join(CONFIG_DIR, "file_index.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")

# Fixed storage server layout (two replicas per file).
SERVER_NAMES = ("server1", "server2")


def server_dir(server_name):
    """Root directory of a storage server."""
    return os.path.join(SERVERS_DIR, server_name)


def client_dir(client_id):
    """Directory of a client process, e.g. clients/client_1234."""
    return os.path.join(CLIENTS_DIR, f"client_{client_id}")


def client_cache_dir(client_id):
    """Local cache directory of a client process."""
    return os.path.join(client_dir(client_id), "cache")


def ensure_directories():
    """Create all system directories (idempotent)."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR, LOCKS_DIR):
        os.makedirs(directory, exist_ok=True)
    for server in SERVER_NAMES:
        os.makedirs(server_dir(server), exist_ok=True)
