"""System configuration, user accounts and permission levels."""

import os

from distributed_fs import paths
from distributed_fs.json_store import read_json, write_json

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(paths.SERVER_NAMES),
    "max_clients": 3,
    "cache_size": 10,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
    "replicas": 2,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}


def load_system_config():
    config = dict(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(paths.SYSTEM_CONFIG_FILE, None)
    if isinstance(stored, dict):
        config.update(stored)
    return config


def load_users():
    stored = read_json(paths.USERS_FILE, None)
    if isinstance(stored, dict):
        return stored
    return dict(DEFAULT_USERS)


def ensure_default_configs():
    if not os.path.isfile(paths.SYSTEM_CONFIG_FILE):
        write_json(paths.SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(paths.USERS_FILE):
        write_json(paths.USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(paths.PERMISSIONS_FILE):
        write_json(paths.PERMISSIONS_FILE, {})
