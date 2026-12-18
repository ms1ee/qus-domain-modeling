"""Filesystem layout used by the distributed file system.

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

SERVER_NAMES = ("server1", "server2")

LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")


def ensure_dirs():
    """Create the directory structure required by the system."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for server in SERVER_NAMES:
        os.makedirs(server_root(server), exist_ok=True)


def server_root(server):
    return os.path.join(SERVERS_DIR, server)


def user_server_dir(server, owner):
    return os.path.join(SERVERS_DIR, server, owner)


def client_dir(client_id):
    return os.path.join(CLIENTS_DIR, client_id)


def client_cache_dir(client_id):
    return os.path.join(CLIENTS_DIR, client_id, "cache")
