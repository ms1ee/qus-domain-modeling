"""File system locations used by the distributed file system."""

import os

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")
LOG_FILE = os.path.join(LOGS_DIR, "operations.log")

SERVER_NAMES = ("server1", "server2")


def server_dir(server_name):
    """Return the directory of a storage server."""
    return os.path.join(SERVERS_DIR, server_name)


def client_dir(client_id):
    """Return the directory of a client process."""
    return os.path.join(CLIENTS_DIR, client_id)
