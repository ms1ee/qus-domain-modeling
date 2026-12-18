"""Filesystem layout of the system. All system directories live under src/."""
import os

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
LOCKS_DIR = os.path.join(TEMP_DIR, "locks")
QUEUE_DIR = os.path.join(TEMP_DIR, "queue")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")

SERVER_NAMES = ("server1", "server2")


def server_dir(server_name):
    return os.path.join(SERVERS_DIR, server_name)


def ensure_base_dirs():
    """Create all system directories, including servers/server1 and servers/server2."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR,
                      LOCKS_DIR, QUEUE_DIR):
        os.makedirs(directory, exist_ok=True)
    for server in SERVER_NAMES:
        os.makedirs(server_dir(server), exist_ok=True)
