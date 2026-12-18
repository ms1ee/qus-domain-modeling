"""Filesystem locations used by the distributed file system.

All system directories live under src/, regardless of the current working directory.
"""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")
LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")

DEFAULT_SERVERS = ("server1", "server2")


def ensure_layout(server_names=()):
    """Create the directory layout, including server1 and server2 directories."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, LOGS_DIR, TEMP_DIR, SERVERS_DIR):
        os.makedirs(directory, exist_ok=True)
    for name in tuple(DEFAULT_SERVERS) + tuple(server_names):
        os.makedirs(os.path.join(SERVERS_DIR, name), exist_ok=True)
