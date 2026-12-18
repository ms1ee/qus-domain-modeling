"""Directory layout and global constants.

All system directories live under src/ regardless of the working directory.
"""
import os

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")
LOCK_DIR = os.path.join(TEMP_DIR, "locks")

LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")

SERVER_NAMES = ("server1", "server2")
PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
OPERATION_TIMEOUT = 30.0
MAX_FILE_SIZE = 500 * 1024
MAX_CLIENTS = 3
CACHE_SIZE = 10


def ensure_dirs():
    """Create the required directory structure if it is missing."""
    dirs = [CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR, LOCK_DIR]
    dirs += [os.path.join(SERVERS_DIR, name) for name in SERVER_NAMES]
    for directory in dirs:
        os.makedirs(directory, exist_ok=True)
