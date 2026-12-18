"""Directory and file locations. All system directories live under src/."""

import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

LOG_FILE = os.path.join(LOGS_DIR, "system.log")
OPERATIONS_LOG = os.path.join(LOGS_DIR, "operations.log")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system_config.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")

DEFAULT_SERVER_NAMES = ("server1", "server2")


def server_dir(server_id):
    return os.path.join(SERVERS_DIR, server_id)


def ensure_base_directories(server_names=DEFAULT_SERVER_NAMES):
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for name in tuple(DEFAULT_SERVER_NAMES) + tuple(server_names):
        os.makedirs(server_dir(name), exist_ok=True)
