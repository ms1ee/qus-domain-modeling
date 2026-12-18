"""System-wide paths, constants and configuration handling.

All system directories live under src/, regardless of the working directory.
"""

from pathlib import Path

from distributed_fs.jsonstore import read_json, write_json

BASE_DIR = Path(__file__).resolve().parent.parent  # src/
CONFIG_DIR = BASE_DIR / "config"
CLIENTS_DIR = BASE_DIR / "clients"
SERVERS_DIR = BASE_DIR / "servers"
LOGS_DIR = BASE_DIR / "logs"
TEMP_DIR = BASE_DIR / "temp"

USERS_FILE = CONFIG_DIR / "users.json"
SYSTEM_CONFIG_FILE = CONFIG_DIR / "system.json"
PERMISSIONS_FILE = CONFIG_DIR / "permissions.json"
FILE_META_FILE = CONFIG_DIR / "file_meta.json"
OPERATION_LOG_FILE = LOGS_DIR / "operations.log"
SESSIONS_FILE = TEMP_DIR / "sessions.json"

SERVER_IDS = ("server1", "server2")
PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
MAX_FILE_BYTES = 500 * 1024
REPLICA_COUNT = 2

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(SERVER_IDS),
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size_kb": 500,
    "replica_count": REPLICA_COUNT,
}


def ensure_directories():
    """Create the directory layout and default configuration files if missing."""
    directories = [CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR]
    directories.extend(SERVERS_DIR / server_id for server_id in SERVER_IDS)
    for directory in directories:
        directory.mkdir(parents=True, exist_ok=True)

    if not USERS_FILE.exists():
        write_json(USERS_FILE, DEFAULT_USERS)
    if not SYSTEM_CONFIG_FILE.exists():
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not PERMISSIONS_FILE.exists():
        write_json(PERMISSIONS_FILE, {})
    if not FILE_META_FILE.exists():
        write_json(FILE_META_FILE, {})


def load_users():
    """Return the user table: {username: {"password": ...}}."""
    users = read_json(USERS_FILE, None)
    if not isinstance(users, dict):
        users = dict(DEFAULT_USERS)
    return users


def load_system_config():
    """Return system parameters merged over the defaults."""
    config = dict(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    config["cache_size"] = int(config["cache_size"])
    config["max_clients"] = int(config["max_clients"])
    config["operation_timeout"] = float(config["operation_timeout"])
    return config
