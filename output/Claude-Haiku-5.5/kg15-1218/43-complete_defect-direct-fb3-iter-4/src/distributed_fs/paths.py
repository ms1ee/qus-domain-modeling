"""File system locations used by the distributed file system.

All system directories live under src/, regardless of the working directory.
"""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")
LOCKS_DIR = os.path.join(TEMP_DIR, "locks")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
OPERATIONS_LOG = os.path.join(LOGS_DIR, "operations.log")


def server_dir(server_name):
    """Return the root directory of a storage server, e.g. servers/server1."""
    return os.path.join(SERVERS_DIR, server_name)
