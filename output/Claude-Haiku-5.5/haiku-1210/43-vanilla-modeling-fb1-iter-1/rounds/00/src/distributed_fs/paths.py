"""Filesystem locations used by the distributed file system.

All system directories live under the src/ directory, regardless of the
current working directory.
"""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")
LOG_FILE = os.path.join(LOGS_DIR, "operations.log")

DEFAULT_SERVER_IDS = ("server1", "server2")


def server_root(server_id):
    """Return the root directory of a storage server."""
    return os.path.join(SERVERS_DIR, server_id)


def queue_file_path(file_id):
    """Return the operation queue file path for a file identifier."""
    return os.path.join(TEMP_DIR, f"queue_{file_id}.json")


def lock_file_path(name):
    """Return the lock file path for a named resource."""
    return os.path.join(TEMP_DIR, f"{name}.lock")


def client_dir(client_id):
    """Return the directory holding a client's local data."""
    return os.path.join(CLIENTS_DIR, client_id)


def ensure_base_dirs(server_ids=DEFAULT_SERVER_IDS):
    """Create the standard directory structure if it does not exist."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for server_id in server_ids:
        os.makedirs(server_root(server_id), exist_ok=True)
