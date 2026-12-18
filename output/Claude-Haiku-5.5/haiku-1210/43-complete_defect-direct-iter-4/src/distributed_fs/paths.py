"""File system locations used by the distributed file system.

All system directories live under src/, regardless of the working directory.
"""
import os

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")
QUEUE_DIR = os.path.join(TEMP_DIR, "queue")
LOCK_DIR = os.path.join(TEMP_DIR, "locks")

SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
# File metadata index (owner, permission, size, checksum, replica locations),
# keyed by file identifier "{owner_id}_{file_name}".
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")

SERVER_NAMES = ("server1", "server2")


def ensure_base_dirs():
    """Create every system directory required by the program (idempotent)."""
    directories = [
        CONFIG_DIR,
        CLIENTS_DIR,
        SERVERS_DIR,
        LOGS_DIR,
        TEMP_DIR,
        QUEUE_DIR,
        LOCK_DIR,
    ]
    directories.extend(os.path.join(SERVERS_DIR, name) for name in SERVER_NAMES)
    for directory in directories:
        os.makedirs(directory, exist_ok=True)
