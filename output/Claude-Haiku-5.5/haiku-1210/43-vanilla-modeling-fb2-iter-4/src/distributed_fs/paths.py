"""File system locations and shared constants for the distributed file system."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")

SERVER_NAMES = ("server1", "server2")
PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
LOCK_TIMEOUT_SECONDS = 30
MAX_FILE_SIZE = 500 * 1024


def current_client_id():
    """Return the client identifier of this process."""
    return f"client_{os.getpid()}"


def ensure_dirs(server_names=SERVER_NAMES):
    """Create the required directory structure if it does not exist."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for server in server_names:
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)
