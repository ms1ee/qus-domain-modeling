"""System directories and configuration files (config/ directory)."""
import copy
import os

from .constants import (
    CLIENTS_DIR,
    CONFIG_DIR,
    DEFAULT_SYSTEM_CONFIG,
    DEFAULT_USERS,
    LOGS_DIR,
    SERVER_NAMES,
    SERVERS_DIR,
    SYSTEM_CONFIG_FILE,
    TEMP_DIR,
    USERS_FILE,
)
from .jsonstore import load_json, save_json


def ensure_directories():
    """Create the directory structure (idempotent)."""
    directories = [CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR]
    directories += [os.path.join(SERVERS_DIR, name) for name in SERVER_NAMES]
    for directory in directories:
        os.makedirs(directory, exist_ok=True)


def ensure_default_configs():
    """Write default user and system configuration files if they are missing."""
    if not os.path.isfile(USERS_FILE):
        save_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        save_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)


def load_users():
    """Return the user table {username: {"password": ...}}."""
    users = load_json(USERS_FILE, DEFAULT_USERS)
    if not isinstance(users, dict):
        return copy.deepcopy(DEFAULT_USERS)
    return users


def load_system_config():
    """Return the system configuration merged with defaults."""
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = load_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    # The storage layout is fixed to two storage server directories.
    config["storage_servers"] = list(SERVER_NAMES)
    for key in ("max_clients", "cache_size", "operation_timeout", "max_file_bytes"):
        config[key] = int(config[key])
    return config
