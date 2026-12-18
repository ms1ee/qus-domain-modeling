"""File system locations used by the distributed file system.

All system directories live under ``src/`` regardless of the working directory.
"""

import os

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

SYSTEM_LOG_FILE = os.path.join(LOGS_DIR, "system.log")
OPERATIONS_LOG_FILE = os.path.join(LOGS_DIR, "operations.log")

USERS_CONFIG_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_CONFIG_FILE = os.path.join(CONFIG_DIR, "permissions.json")

SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
SESSIONS_LOCK_FILE = os.path.join(TEMP_DIR, "sessions.lock")
PERMISSIONS_LOCK_FILE = os.path.join(TEMP_DIR, "permissions.lock")

DEFAULT_SERVER_NAMES = ("server1", "server2")


def server_dir(server_name):
    """Return the directory of a storage server."""
    return os.path.join(SERVERS_DIR, server_name)


def client_root_dir(client_id):
    """Return the per-client root directory under clients/."""
    return os.path.join(CLIENTS_DIR, client_id)


def client_cache_dir(client_id):
    """Return the local cache directory of a client (clients/<id>/cache)."""
    return os.path.join(client_root_dir(client_id), "cache")


def write_lock_file(file_id):
    """Return the lock file path guarding writes to a file."""
    return os.path.join(TEMP_DIR, f"write_{file_id}.lock")


def queue_lock_file(file_id):
    """Return the lock file path guarding the operation queue of a file."""
    return os.path.join(TEMP_DIR, f"queue_{file_id}.lock")


def queue_file(file_id):
    """Return the operation queue file path of a file (stays in temp/)."""
    return os.path.join(TEMP_DIR, f"queue_{file_id}.queue")


def ensure_directories(server_names=DEFAULT_SERVER_NAMES):
    """Create all system directories, including the storage server directories."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for name in server_names:
        os.makedirs(server_dir(name), exist_ok=True)
