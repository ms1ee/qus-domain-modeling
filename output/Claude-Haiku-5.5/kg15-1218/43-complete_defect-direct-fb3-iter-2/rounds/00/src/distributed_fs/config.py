"""Paths, default configuration and JSON helpers shared by all modules."""

import copy
import json
import os
import re
import threading

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
SESSIONS_LOCK = os.path.join(TEMP_DIR, "sessions.lock")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")
METADATA_LOCK = os.path.join(TEMP_DIR, "metadata.lock")
PERMISSIONS_LOCK = os.path.join(TEMP_DIR, "permissions.lock")

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
MAX_FILE_SIZE = 500 * 1024
REPLICA_COUNT = 2
NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")

DEFAULT_SYSTEM_CONFIG = {
    "servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": MAX_FILE_SIZE,
}

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}

_json_lock = threading.Lock()


def server_dir(server):
    return os.path.join(SERVERS_DIR, server)


def replica_dir(server, owner):
    return os.path.join(SERVERS_DIR, server, owner)


def replica_path(server, owner, identifier):
    return os.path.join(SERVERS_DIR, server, owner, identifier)


def client_cache_dir(client_id):
    return os.path.join(CLIENTS_DIR, f"client_{client_id}", "cache")


def file_identifier(owner, name):
    return f"{owner}_{name}"


def ensure_directories(server_names=None):
    names = list(server_names or DEFAULT_SYSTEM_CONFIG["servers"])
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for server in names:
        os.makedirs(server_dir(server), exist_ok=True)


def ensure_config_files():
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.exists(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.exists(USERS_FILE):
        write_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.exists(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def load_system_config():
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    config.update(read_json(SYSTEM_CONFIG_FILE, {}))
    return config


def read_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (FileNotFoundError, json.JSONDecodeError):
        return copy.deepcopy(default)


def write_json(path, data):
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with _json_lock:
        tmp_path = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
        os.replace(tmp_path, path)
