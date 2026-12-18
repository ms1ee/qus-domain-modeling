"""Filesystem locations used by the distributed file system.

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

SERVER_NAMES = ("server1", "server2")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
SESSIONS_LOCK = os.path.join(TEMP_DIR, "sessions.lock")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")
METADATA_LOCK = os.path.join(TEMP_DIR, "metadata.lock")
SYSTEM_LOG = os.path.join(LOGS_DIR, "system.log")
OPERATIONS_LOG = os.path.join(LOGS_DIR, "operations.log")


def server_dir(server):
    """Return the directory of a storage server."""
    return os.path.join(SERVERS_DIR, server)


def file_lock_path(file_id):
    """Return the lock file used for exclusive writes of one file."""
    return os.path.join(TEMP_DIR, f"{file_id}.lock")


def queue_file_path(file_id):
    """Return the operation queue file of one file."""
    return os.path.join(TEMP_DIR, f"queue_{file_id}.queue")


def ensure_base_dirs():
    """Create the required directory structure if it does not exist."""
    directories = [CONFIG_DIR, CLIENTS_DIR, LOGS_DIR, TEMP_DIR]
    directories.extend(server_dir(name) for name in SERVER_NAMES)
    for directory in directories:
        os.makedirs(directory, exist_ok=True)
