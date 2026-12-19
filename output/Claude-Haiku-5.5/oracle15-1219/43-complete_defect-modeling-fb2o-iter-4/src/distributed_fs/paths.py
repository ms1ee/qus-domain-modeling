"""Filesystem locations used by the distributed file system.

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
LOCKS_DIR = os.path.join(TEMP_DIR, "locks")
# Operation queue files are written directly into temp/ (PRD: temporary files in temp/).
QUEUE_DIR = TEMP_DIR

SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
OPERATION_LOG_FILE = os.path.join(LOGS_DIR, "operations.log")

STORAGE_SERVER_IDS = ("server1", "server2")


def server_directory(server_id):
    """Return the directory of a storage server."""
    return os.path.join(SERVERS_DIR, server_id)


def ensure_base_dirs():
    """Create all required system directories."""
    dirs = [CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR, LOCKS_DIR]
    dirs.extend(server_directory(sid) for sid in STORAGE_SERVER_IDS)
    for directory in dirs:
        os.makedirs(directory, exist_ok=True)
