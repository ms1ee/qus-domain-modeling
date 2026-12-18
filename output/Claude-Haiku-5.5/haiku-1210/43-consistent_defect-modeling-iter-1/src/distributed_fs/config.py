"""Shared paths, constants, configuration helpers and the common error type."""
import copy
import json
import os

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

LOG_FILE = os.path.join(LOGS_DIR, "system.log")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_CONFIG_FILE = os.path.join(CONFIG_DIR, "users.json")

STORAGE_SERVERS = ["server1", "server2"]
REPLICA_COUNT = 2
PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
PERMISSION_ALIASES = {"shared": "full"}


class FSError(Exception):
    """User-facing error. The message is shown directly to the user."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


def default_system_config():
    return {
        "storage_servers": list(STORAGE_SERVERS),
        "max_clients": 3,
        "cache_size": 5,
        "operation_timeout": 60,
        "max_file_size": 500 * 1024,
        "replica_count": REPLICA_COUNT,
    }


def default_users():
    return {"user1": "password123", "user2": "password234", "user3": "password345"}


def load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    os.replace(tmp_path, path)


def load_system_config():
    config = default_system_config()
    data = load_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(data, dict):
        config.update(data)
    return config


def load_users():
    data = load_json(USERS_CONFIG_FILE, default_users())
    if not isinstance(data, dict):
        return default_users()
    return data


def ensure_directories():
    """Create the directory structure and default configuration files if missing."""
    for path in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(path, exist_ok=True)
    for name in STORAGE_SERVERS:
        os.makedirs(os.path.join(SERVERS_DIR, name), exist_ok=True)
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        save_json(SYSTEM_CONFIG_FILE, default_system_config())
    if not os.path.isfile(USERS_CONFIG_FILE):
        save_json(USERS_CONFIG_FILE, default_users())
