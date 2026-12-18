"""System, user and permission configuration files under config/."""

import os

from distributed_fs.common import (CACHE_SIZE, CONFIG_DIR, MAX_CLIENTS, MAX_FILE_SIZE,
                                   OPERATION_TIMEOUT, REPLICA_COUNT, SERVER_NAMES,
                                   read_json, write_json)

SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}


def default_system_config():
    return {
        "storage_servers": list(SERVER_NAMES),
        "max_clients": MAX_CLIENTS,
        "cache_size": CACHE_SIZE,
        "operation_timeout": OPERATION_TIMEOUT,
        "replica_count": REPLICA_COUNT,
        "max_file_size": MAX_FILE_SIZE,
    }


def load_system_config():
    defaults = default_system_config()
    stored = read_json(SYSTEM_CONFIG_FILE, None)
    if not isinstance(stored, dict):
        write_json(SYSTEM_CONFIG_FILE, defaults)
        return defaults
    merged = dict(defaults)
    merged.update(stored)
    return merged


def load_users():
    """Return a mapping of username -> password from config/users.json."""
    stored = read_json(USERS_FILE, None)
    if not isinstance(stored, dict) or not stored:
        stored = {name: {"password": pw} for name, pw in DEFAULT_USERS.items()}
        write_json(USERS_FILE, stored)
    users = {}
    for name, info in stored.items():
        if isinstance(info, dict):
            users[name] = str(info.get("password", ""))
        else:
            users[name] = str(info)
    return users


def load_permissions():
    data = read_json(PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def save_permissions(permissions):
    write_json(PERMISSIONS_FILE, permissions)


def ensure_config_files():
    load_system_config()
    load_users()
    if not os.path.exists(PERMISSIONS_FILE):
        save_permissions({})
