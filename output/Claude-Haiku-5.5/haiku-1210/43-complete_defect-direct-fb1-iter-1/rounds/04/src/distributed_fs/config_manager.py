"""Configuration files in config/ and generic JSON helpers."""
import copy
import json
import os

from distributed_fs import paths

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
    "replica_count": 2,
}

VALID_PERMISSIONS = ("full", "writable", "readonly", "private")


def read_json(path, default=None):
    """Read JSON; return a copy of default when missing or unreadable."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    """Atomically write JSON (temp file + replace)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, sort_keys=True)
    os.replace(tmp, path)


def ensure_default_configs():
    os.makedirs(paths.CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(paths.USERS_FILE):
        write_json(paths.USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(paths.SYSTEM_CONFIG_FILE):
        write_json(paths.SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(paths.PERMISSIONS_FILE):
        write_json(paths.PERMISSIONS_FILE, {})


def load_users():
    users = read_json(paths.USERS_FILE, DEFAULT_USERS)
    return users if isinstance(users, dict) else copy.deepcopy(DEFAULT_USERS)


def load_system_config():
    cfg = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(paths.SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        cfg.update(stored)
    return cfg


def load_permissions():
    data = read_json(paths.PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def save_permissions(data):
    write_json(paths.PERMISSIONS_FILE, data)
