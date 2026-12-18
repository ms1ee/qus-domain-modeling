"""Directory and file locations used by the distributed file system.

All system directories live under src/, regardless of the working directory.
"""

import os

DEFAULT_SERVERS = ("server1", "server2")

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")
LOCKS_DIR = os.path.join(TEMP_DIR, "locks")
QUEUE_DIR = os.path.join(TEMP_DIR, "queue")

SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
OPERATIONS_LOG = os.path.join(LOGS_DIR, "operations.log")


def server_dir(server_id):
    """Return the directory of a storage server, e.g. servers/server1."""
    return os.path.join(SERVERS_DIR, server_id)


def ensure_base_dirs(server_ids=DEFAULT_SERVERS):
    """Create all required system directories if they do not exist."""
    directories = [CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR,
                   TEMP_DIR, LOCKS_DIR, QUEUE_DIR]
    directories.extend(server_dir(server_id) for server_id in server_ids)
    for directory in directories:
        os.makedirs(directory, exist_ok=True)
