"""Directory and file locations used by the distributed file system.

All system directories are resolved relative to the src/ directory, so the
program behaves the same regardless of the current working directory.
"""

import os

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")
LOCKS_DIR = os.path.join(TEMP_DIR, "locks")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
FILE_INDEX_FILE = os.path.join(CONFIG_DIR, "file_index.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
OPERATIONS_LOG = os.path.join(LOGS_DIR, "operations.log")

REQUIRED_SERVER_DIRS = ("server1", "server2")


def ensure_base_dirs():
    """Create the required directory structure if it does not exist."""
    dirs = [CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR, LOCKS_DIR]
    dirs.extend(os.path.join(SERVERS_DIR, name) for name in REQUIRED_SERVER_DIRS)
    for directory in dirs:
        os.makedirs(directory, exist_ok=True)
