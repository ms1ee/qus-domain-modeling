"""Paths, constants and configuration loading."""
import copy
import os

from distributed_fs.utils import read_json, write_json

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")
LOCKS_DIR = os.path.join(TEMP_DIR, "locks")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
FILE_META_FILE = os.path.join(CONFIG_DIR, "file_meta.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
OPERATION_LOG_FILE = os.path.join(LOGS_DIR, "operations.log")

SERVER_NAMES = ("server1", "server2")
PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
DEFAULT_PERMISSION = "private"

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM = {
    "storage_servers": list(SERVER_NAMES),
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
    "replica_count": 2,
}


def ensure_layout():
    """Create all system directories and default configuration files if missing."""
    directories = [CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR, LOCKS_DIR]
    directories += [os.path.join(SERVERS_DIR, name) for name in SERVER_NAMES]
    for directory in directories:
        os.makedirs(directory, exist_ok=True)
    if not os.path.isfile(USERS_FILE):
        write_json(USERS_FILE, {"users": [{"username": u, "password": p}
                                          for u, p in DEFAULT_USERS.items()]})
    if not os.path.isfile(SYSTEM_FILE):
        write_json(SYSTEM_FILE, DEFAULT_SYSTEM)
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})
    if not os.path.isfile(FILE_META_FILE):
        write_json(FILE_META_FILE, {})


def load_users():
    """Return a dict mapping username to password from config/users.json."""
    data = read_json(USERS_FILE, {})
    users = {}
    entries = data.get("users", []) if isinstance(data, dict) else []
    for entry in entries:
        if isinstance(entry, dict) and "username" in entry and "password" in entry:
            users[str(entry["username"])] = str(entry["password"])
    return users


def load_system_config():
    """Return system parameters merged from defaults and config/system.json."""
    config = copy.deepcopy(DEFAULT_SYSTEM)
    stored = read_json(SYSTEM_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    config["storage_servers"] = list(SERVER_NAMES)
    config["cache_size"] = int(config["cache_size"])
    config["max_clients"] = int(config["max_clients"])
    config["operation_timeout"] = int(config["operation_timeout"])
    config["max_file_size"] = int(config["max_file_size"])
    return config
