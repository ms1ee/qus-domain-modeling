"""Filesystem locations used by the system. All paths are anchored at src/."""
import os

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
LOG_FILE = os.path.join(LOGS_DIR, "operations.log")

STORAGE_SERVER_NAMES = ("server1", "server2")


def storage_server_dir(name):
    return os.path.join(SERVERS_DIR, name)


def client_dir(client_id):
    return os.path.join(CLIENTS_DIR, client_id)


def ensure_base_dirs():
    """Create the fixed directory structure if it does not exist."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for name in STORAGE_SERVER_NAMES:
        os.makedirs(storage_server_dir(name), exist_ok=True)
