"""Filesystem layout constants. All system directories live under src/."""
import os

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")
LOCKS_DIR = os.path.join(TEMP_DIR, "locks")
# Operation queue files are kept directly in temp/ (named queue_*.json).
QUEUE_DIR = TEMP_DIR

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
OPERATIONS_LOG = os.path.join(LOGS_DIR, "operations.log")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "file_index.json")

SERVER_NAMES = ("server1", "server2")


def server_dir(server_name):
    """Root directory of a storage server."""
    return os.path.join(SERVERS_DIR, server_name)


def client_cache_dir(client_id):
    """Local cache directory of a client: clients/<client_id>/cache."""
    return os.path.join(CLIENTS_DIR, client_id, "cache")


def ensure_layout():
    """Create all required directories (idempotent)."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR,
                      TEMP_DIR, LOCKS_DIR):
        os.makedirs(directory, exist_ok=True)
    for name in SERVER_NAMES:
        os.makedirs(server_dir(name), exist_ok=True)
