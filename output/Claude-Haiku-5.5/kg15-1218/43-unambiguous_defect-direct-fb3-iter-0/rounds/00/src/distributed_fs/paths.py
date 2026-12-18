"""Filesystem layout constants for the distributed file system.

All system directories live under src/, regardless of the working directory.
"""
import os

PKG_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PKG_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")
OPLOG_FILE = os.path.join(LOGS_DIR, "operations.log")

SERVER_NAMES = ("server1", "server2")


def server_root(server):
    """Root directory of a storage server, e.g. servers/server1."""
    return os.path.join(SERVERS_DIR, server)


def client_dir(session_id):
    """Directory of a client, e.g. clients/client1."""
    return os.path.join(CLIENTS_DIR, session_id)


def cache_dir(session_id):
    """Local cache directory of a client, e.g. clients/client1/cache."""
    return os.path.join(client_dir(session_id), "cache")


def ensure_dirs():
    """Create the required directory structure if it does not exist."""
    for folder in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(folder, exist_ok=True)
    for server in SERVER_NAMES:
        os.makedirs(server_root(server), exist_ok=True)
