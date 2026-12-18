"""Configuration file handling (config/ directory) and JSON helpers."""
import copy
import json
import os

from distributed_fs import paths

SYSTEM_FILE = os.path.join(paths.CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(paths.CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(paths.CONFIG_DIR, "permissions.json")

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(paths.SERVER_NAMES),
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 60,
    "max_file_size": 500 * 1024,
}

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}


def read_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, sort_keys=True)
    os.replace(tmp_path, path)


def load_system_config():
    if not os.path.isfile(SYSTEM_FILE):
        write_json(SYSTEM_FILE, DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_FILE, {})
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    if isinstance(stored, dict):
        config.update(stored)
    return config


def ensure_default_users():
    if not os.path.isfile(USERS_FILE):
        write_json(USERS_FILE, DEFAULT_USERS)


def load_users():
    users = read_json(USERS_FILE, DEFAULT_USERS)
    if not isinstance(users, dict):
        users = copy.deepcopy(DEFAULT_USERS)
    return users


def load_permissions():
    data = read_json(PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def save_permissions(permissions):
    write_json(PERMISSIONS_FILE, permissions)
