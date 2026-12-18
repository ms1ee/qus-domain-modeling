"""Directory and file locations. All system directories live under src/."""
import os

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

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
SESSION_LOCK_FILE = os.path.join(TEMP_DIR, "sessions.lock")
PERMISSIONS_LOCK_FILE = os.path.join(TEMP_DIR, "permissions.lock")
QUEUE_LOCK_FILE = os.path.join(TEMP_DIR, "queue.lock")


def ensure_base_dirs():
    """Create the system directory structure if missing."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)


def lock_file_path(file_id):
    """Resource lock file used while a file is being written."""
    return os.path.join(TEMP_DIR, f"lock_{file_id}.lock")


def queue_file_path(file_id):
    """Operation queue file for a file (queue_<filename>)."""
    return os.path.join(TEMP_DIR, f"queue_{file_id}.json")
