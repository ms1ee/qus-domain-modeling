"""Central definition of all on-disk locations used by the system."""
import os

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")

SERVER_IDS = ("server1", "server2")


def server_dir(server_id):
    return os.path.join(SERVERS_DIR, server_id)


def user_server_dir(server_id, user_id):
    return os.path.join(SERVERS_DIR, server_id, user_id)


def client_dir(client_id):
    return os.path.join(CLIENTS_DIR, client_id)


def cache_dir_for(client_id):
    return os.path.join(CLIENTS_DIR, client_id, "cache")


def ensure_base_dirs():
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for server_id in SERVER_IDS:
        os.makedirs(server_dir(server_id), exist_ok=True)
