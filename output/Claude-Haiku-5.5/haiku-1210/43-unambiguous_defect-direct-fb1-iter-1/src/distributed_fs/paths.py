"""Filesystem layout of the system. All system directories live under src/."""

import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CONFIG_DIR = os.path.join(BASE_DIR, "config")
CLIENTS_DIR = os.path.join(BASE_DIR, "clients")
SERVERS_DIR = os.path.join(BASE_DIR, "servers")
LOGS_DIR = os.path.join(BASE_DIR, "logs")
TEMP_DIR = os.path.join(BASE_DIR, "temp")
LOCKS_DIR = os.path.join(TEMP_DIR, "locks")

OPLOG_PATH = os.path.join(LOGS_DIR, "operations.log")
SYSTEM_CONFIG_PATH = os.path.join(CONFIG_DIR, "system.json")
USERS_CONFIG_PATH = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_PATH = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_PATH = os.path.join(TEMP_DIR, "sessions.json")
METADATA_PATH = os.path.join(SERVERS_DIR, "metadata.json")

DEFAULT_SERVERS = ("server1", "server2")


def ensure_layout(server_names=DEFAULT_SERVERS):
    """Create the required directory structure if it does not exist yet."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR, LOCKS_DIR):
        os.makedirs(directory, exist_ok=True)
    for name in tuple(server_names) + tuple(DEFAULT_SERVERS):
        os.makedirs(os.path.join(SERVERS_DIR, name), exist_ok=True)
