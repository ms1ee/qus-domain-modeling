"""System configuration, users and permission storage."""
import copy
import os

from .common import FSError, read_json, write_json
from .locks import run_locked
from .paths import (
    CONFIG_DIR,
    PERMISSIONS_FILE,
    PERMISSIONS_LOCK,
    SYSTEM_CONFIG_FILE,
    USERS_FILE,
)

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}

DEFAULT_SYSTEM_CONFIG = {
    "servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 60,
    "max_file_size": 512000,
}

PERMISSION_ALIASES = {
    "full": "full",
    "shared": "full",
    "writable": "writable",
    "readonly": "readonly",
    "private": "private",
}


def ensure_default_config():
    """Create the config directory and default configuration files if missing."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(USERS_FILE):
        write_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def load_system_config():
    ensure_default_config()
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    if not isinstance(config["servers"], list) or not config["servers"]:
        config["servers"] = list(DEFAULT_SYSTEM_CONFIG["servers"])
    config["servers"] = [str(s) for s in config["servers"]]
    config["max_clients"] = int(config["max_clients"])
    config["cache_size"] = int(config["cache_size"])
    config["operation_timeout"] = float(config["operation_timeout"])
    config["max_file_size"] = int(config["max_file_size"])
    return config


def load_users():
    data = read_json(USERS_FILE, None)
    if not isinstance(data, dict):
        data = copy.deepcopy(DEFAULT_USERS)
    return data


def load_permissions():
    data = read_json(PERMISSIONS_FILE, None)
    if not isinstance(data, dict):
        data = {}
    return data


def update_permissions(mutator):
    """Apply mutator(dict) to the permissions file under an exclusive lock."""

    def run():
        data = load_permissions()
        result = mutator(data)
        write_json(PERMISSIONS_FILE, data)
        return result

    return run_locked(PERMISSIONS_LOCK, run, timeout=5.0)


def normalize_permission(value):
    key = str(value).strip().lower()
    if key not in PERMISSION_ALIASES:
        raise FSError("Invalid permission. Use writable, readonly, or private.")
    return PERMISSION_ALIASES[key]
