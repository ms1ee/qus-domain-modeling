"""Filesystem layout. All system directories live under src/."""
import os

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")
LOCKS_DIR = os.path.join(TEMP_DIR, "locks")

OPERATIONS_LOG = os.path.join(LOGS_DIR, "operations.log")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")

STORAGE_SERVERS = ("server1", "server2")


def server_root(server_id):
    """Root directory of a storage server."""
    return os.path.join(SERVERS_DIR, server_id)


def client_dir(client_id):
    """Directory holding a client's local data (cache)."""
    return os.path.join(CLIENTS_DIR, client_id)


def ensure_base_dirs():
    """Create all required directory structures."""
    directories = [CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR, LOCKS_DIR]
    directories.extend(server_root(server_id) for server_id in STORAGE_SERVERS)
    for directory in directories:
        os.makedirs(directory, exist_ok=True)
