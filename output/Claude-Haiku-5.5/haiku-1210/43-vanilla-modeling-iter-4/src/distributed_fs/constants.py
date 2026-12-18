"""Shared constants, directory layout and user-facing messages."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
LOG_FILE = os.path.join(LOGS_DIR, "operations.log")

SERVER_NAMES = ("server1", "server2")
PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
DEFAULT_MAX_CLIENTS = 3
DEFAULT_CACHE_SIZE = 5
DEFAULT_OPERATION_TIMEOUT = 30
MAX_FILE_BYTES = 500 * 1024

MAX_CLIENTS_MESSAGE = "Maximum number of clients reached."
PERMISSION_DENIED_MESSAGE = "Permission denied."
BUSY_MESSAGE = "File is being written by another process, please retry later."
NOT_LOGGED_IN_MESSAGE = "Please login first."

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(SERVER_NAMES),
    "max_clients": DEFAULT_MAX_CLIENTS,
    "cache_size": DEFAULT_CACHE_SIZE,
    "operation_timeout": DEFAULT_OPERATION_TIMEOUT,
    "max_file_bytes": MAX_FILE_BYTES,
}
