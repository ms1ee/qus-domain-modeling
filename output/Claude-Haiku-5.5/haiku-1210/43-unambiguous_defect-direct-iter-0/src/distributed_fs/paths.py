"""Filesystem locations used by the distributed file system.

All system directories live under src/, regardless of the current working directory.
"""

import os
import shutil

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
SESSIONS_LOCK = os.path.join(TEMP_DIR, "sessions.lock")
CATALOG_LOCK = os.path.join(TEMP_DIR, "catalog.lock")
INDEX_FILE = os.path.join(SERVERS_DIR, "index.json")

DEFAULT_SERVERS = ("server1", "server2")


def ensure_layout():
    """Create the required directory structure if it does not exist."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for server in DEFAULT_SERVERS:
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)


def clear_directory(directory):
    """Remove all entries inside a directory, keeping the directory itself."""
    if not os.path.isdir(directory):
        return
    for entry in os.listdir(directory):
        full = os.path.join(directory, entry)
        try:
            if os.path.isdir(full) and not os.path.islink(full):
                shutil.rmtree(full)
            else:
                os.remove(full)
        except OSError:
            pass
