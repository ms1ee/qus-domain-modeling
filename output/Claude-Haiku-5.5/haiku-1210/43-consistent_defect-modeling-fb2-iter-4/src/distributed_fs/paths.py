"""Directory layout and well-known file locations.

All system directories live under src/, regardless of the working directory.
"""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

SYSTEM_LOG_FILE = os.path.join(LOGS_DIR, "system.log")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")

SERVER_NAMES = ("server1", "server2")


def client_dir(client_id):
    """Directory holding one client's private data: clients/client_<id>/."""
    return os.path.join(CLIENTS_DIR, f"client_{client_id}")


def client_cache_dir(client_id):
    """Local cache directory of one client: clients/client_<id>/cache/."""
    return os.path.join(client_dir(client_id), "cache")


def ensure_dirs():
    """Create all required directories, including servers/server1 and servers/server2."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, LOGS_DIR, TEMP_DIR, SERVERS_DIR):
        os.makedirs(directory, exist_ok=True)
    for name in SERVER_NAMES:
        os.makedirs(os.path.join(SERVERS_DIR, name), exist_ok=True)
