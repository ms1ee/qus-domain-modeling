"""Filesystem locations used by the distributed file system.

All system directories live under src/, regardless of the working directory.
"""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")
QUEUE_DIR = os.path.join(TEMP_DIR, "queue")
LOCK_DIR = os.path.join(TEMP_DIR, "locks")

SERVER_NAMES = ("server1", "server2")


def server_dir(server_name):
    """Return the storage server directory for the given server name."""
    return os.path.join(SERVERS_DIR, str(server_name))


def client_cache_dir(client_id):
    """Return the cache directory of a client (clients/<id>/cache)."""
    return os.path.join(CLIENTS_DIR, str(client_id), "cache")


def ensure_dirs(create_servers=True):
    """Create the required system directories if they do not exist.

    The storage server directories (servers/server1, servers/server2) are
    created only when create_servers is True, so that removed servers stay
    offline and cleanup leaves servers/ empty.
    """
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR,
                      TEMP_DIR, QUEUE_DIR, LOCK_DIR):
        os.makedirs(directory, exist_ok=True)
    if create_servers:
        for name in SERVER_NAMES:
            os.makedirs(server_dir(name), exist_ok=True)
