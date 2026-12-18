"""Filesystem layout used by the distributed file system.

All system directories live under src/ regardless of the working directory.
"""
import os

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

# Fixed set of storage servers (server1 and server2 are mandatory).
SERVER_IDS = (1, 2)


def server_dir(server_id):
    """Return the directory of storage server ``server_id``."""
    return os.path.join(SERVERS_DIR, f"server{server_id}")


def user_server_dir(server_id, user_id):
    """Return the per-user directory inside a storage server."""
    return os.path.join(server_dir(server_id), user_id)


def client_root_dir(client_id):
    """Return the root directory of a client process."""
    return os.path.join(CLIENTS_DIR, f"client_{client_id}")


def client_cache_dir(client_id):
    """Return the local cache directory of a client process."""
    return os.path.join(client_root_dir(client_id), "cache")


def config_file(name):
    return os.path.join(CONFIG_DIR, name)


def temp_file(name):
    return os.path.join(TEMP_DIR, name)


def log_file():
    return os.path.join(LOGS_DIR, "operations.log")


def ensure_dirs():
    """Create the required directory structure if it does not exist."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for server_id in SERVER_IDS:
        os.makedirs(server_dir(server_id), exist_ok=True)
