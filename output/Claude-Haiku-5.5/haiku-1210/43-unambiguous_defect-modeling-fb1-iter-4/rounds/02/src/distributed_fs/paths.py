"""Filesystem layout of the distributed file system.

Every system directory lives under src/, independent of the working directory.
"""

import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")
QUEUE_DIR = os.path.join(TEMP_DIR, "queue")
LOCK_DIR = os.path.join(TEMP_DIR, "locks")

SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
INDEX_FILE = os.path.join(SERVERS_DIR, "index.json")
OPLOG_FILE = os.path.join(LOGS_DIR, "operations.log")

DEFAULT_STORAGE_SERVERS = ("server1", "server2")


def server_root(server_id):
    """Root directory of a storage server."""
    return os.path.join(SERVERS_DIR, server_id)


def client_root(client_id):
    """Root directory of a client process: clients/client_{PID}/."""
    return os.path.join(CLIENTS_DIR, f"client_{client_id}")


def client_cache_dir(client_id):
    """Local cache directory of a client: clients/client_{PID}/cache/."""
    return os.path.join(client_root(client_id), "cache")


def ensure_layout(server_ids=DEFAULT_STORAGE_SERVERS):
    """Create every system directory, including the storage server roots."""
    ids = list(dict.fromkeys(list(DEFAULT_STORAGE_SERVERS) + list(server_ids)))
    directories = [CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR,
                   QUEUE_DIR, LOCK_DIR]
    directories += [server_root(server_id) for server_id in ids]
    for directory in directories:
        os.makedirs(directory, exist_ok=True)
