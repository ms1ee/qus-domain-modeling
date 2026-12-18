"""File system locations used by the system. Everything lives under src/."""
import os

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
SESSIONS_LOCK_FILE = os.path.join(TEMP_DIR, "sessions.lock")
INDEX_LOCK_FILE = os.path.join(TEMP_DIR, "permissions.lock")

# The fixed pair of storage server directories.
STORAGE_SERVERS = ("server1", "server2")


def server_dir(name):
    return os.path.join(SERVERS_DIR, name)


def ensure_base_dirs():
    """Create the standard directory structure if it does not exist."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for name in STORAGE_SERVERS:
        os.makedirs(server_dir(name), exist_ok=True)
