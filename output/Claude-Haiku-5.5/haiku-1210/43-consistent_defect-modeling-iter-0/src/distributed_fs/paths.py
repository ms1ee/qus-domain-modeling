"""Directory and file locations used by the system (all under src/)."""

import os

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

SERVER_NAMES = ("server1", "server2")

SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_CONFIG_FILE = os.path.join(CONFIG_DIR, "users.json")
OPERATIONS_LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
SYSTEM_LOG_FILE = os.path.join(LOGS_DIR, "system.log")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")


def server_directory(server_name):
    """Return the storage server directory for a server name."""
    return os.path.join(SERVERS_DIR, server_name)


def ensure_base_dirs():
    """Create the system directory structure if it does not exist."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for name in SERVER_NAMES:
        os.makedirs(server_directory(name), exist_ok=True)


def safe_filename(name):
    """Turn an arbitrary resource name into a safe file name component."""
    return "".join(ch if (ch.isalnum() or ch in "._-") else "_" for ch in str(name))
