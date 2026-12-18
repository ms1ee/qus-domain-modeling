"""Location of all system directories and files.

All directories live under src/ regardless of the current working directory.
"""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
FILE_INDEX_FILE = os.path.join(CONFIG_DIR, "file_index.json")

SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
SESSIONS_LOCK = os.path.join(TEMP_DIR, "sessions.lock")
STORE_LOCK = os.path.join(TEMP_DIR, "store.lock")

SYSTEM_LOG = os.path.join(LOGS_DIR, "system.log")
OPERATIONS_LOG = os.path.join(LOGS_DIR, "operations.log")

SERVER_NAMES = ("server1", "server2")


def server_dir(server_name):
    """Root directory of a storage server."""
    return os.path.join(SERVERS_DIR, server_name)


def client_root_dir(pid):
    """Root directory of a client process (clients/client_{PID})."""
    return os.path.join(CLIENTS_DIR, f"client_{pid}")


def client_cache_dir(pid):
    """Local cache directory of a client process (clients/client_{PID}/cache)."""
    return os.path.join(client_root_dir(pid), "cache")


def lock_path_for_file(file_id):
    """Lock file used for inter-process locking of one file."""
    return os.path.join(TEMP_DIR, f"{file_id}.lock")


def queue_path_for_file(file_id):
    """Operation queue file of one file (kept after operations finish)."""
    return os.path.join(TEMP_DIR, f"queue_{file_id}.json")


def ensure_dirs():
    """Create the directory structure required by the system."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for name in SERVER_NAMES:
        os.makedirs(server_dir(name), exist_ok=True)
