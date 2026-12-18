"""Well-known directory and file locations of the file system."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

DEFAULT_SERVERS = ("server1", "server2")

SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
PERMISSIONS_LOCK = os.path.join(TEMP_DIR, "permissions.lock")
SYSTEM_LOG_FILE = os.path.join(LOGS_DIR, "system.log")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
SESSIONS_LOCK = os.path.join(TEMP_DIR, "sessions.lock")


def server_root(server_name):
    """Return the root directory of a storage server."""
    return os.path.join(SERVERS_DIR, server_name)


def ensure_dirs(server_names=()):
    """Create the base directory layout (idempotent)."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    names = list(DEFAULT_SERVERS)
    for name in server_names:
        if name not in names:
            names.append(name)
    for name in names:
        os.makedirs(server_root(name), exist_ok=True)
