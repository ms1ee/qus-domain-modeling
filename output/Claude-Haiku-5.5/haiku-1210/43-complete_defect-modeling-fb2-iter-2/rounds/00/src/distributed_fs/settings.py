"""Paths, default configuration and directory maintenance helpers."""

import os
import shutil

from distributed_fs.fsutil import read_json, write_json_atomic

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")
LOCKS_DIR = os.path.join(TEMP_DIR, "locks")

LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
MAX_FILE_BYTES = 500 * 1024
MAX_NAME_LENGTH = 100
STORAGE_SERVER_NAMES = ("server1", "server2")
REPLICA_COUNT = 2

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(STORAGE_SERVER_NAMES),
    "max_clients": 3,
    "cache_size": 10,
    "operation_timeout": 30,
}


def load_system_config():
    """Return the system configuration merged over the defaults."""
    config = dict(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    config["storage_servers"] = [str(name) for name in config["storage_servers"]]
    for key in ("max_clients", "cache_size", "operation_timeout"):
        config[key] = int(config[key])
    return config


def ensure_layout():
    """Create the directory structure and default configuration files if missing."""
    config = load_system_config()
    directories = [CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR, LOCKS_DIR]
    server_names = list(STORAGE_SERVER_NAMES)
    for name in config["storage_servers"]:
        if name not in server_names:
            server_names.append(name)
    directories.extend(os.path.join(SERVERS_DIR, name) for name in server_names)
    for directory in directories:
        os.makedirs(directory, exist_ok=True)
    if not os.path.isfile(USERS_FILE):
        write_json_atomic(USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json_atomic(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json_atomic(PERMISSIONS_FILE, {})


def cleanup_user_data():
    """Delete user data (contents of servers/, clients/, logs/); keep config/."""
    for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
        if not os.path.isdir(directory):
            continue
        for name in os.listdir(directory):
            path = os.path.join(directory, name)
            if os.path.isdir(path) and not os.path.islink(path):
                shutil.rmtree(path, ignore_errors=True)
            else:
                try:
                    os.remove(path)
                except OSError:
                    pass
    ensure_layout()
