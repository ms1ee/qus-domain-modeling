"""System and user configuration files stored in config/."""
import copy
import os

from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import PERMISSIONS_FILE, SYSTEM_CONFIG_FILE, USERS_FILE

DEFAULT_SYSTEM_CONFIG = {
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 60,
    "storage_servers": ["server1", "server2"],
    "replication_factor": 2,
    "max_file_size": 500 * 1024,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}


def ensure_config_files():
    """Create default configuration files when they are missing."""
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(USERS_FILE):
        write_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def load_system_config():
    """Return the system configuration merged with defaults."""
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    config["max_clients"] = int(config["max_clients"])
    config["cache_size"] = int(config["cache_size"])
    config["operation_timeout"] = int(config["operation_timeout"])
    config["replication_factor"] = int(config["replication_factor"])
    config["max_file_size"] = int(config["max_file_size"])
    config["storage_servers"] = list(config["storage_servers"])
    return config


def load_users():
    """Return a mapping username -> password."""
    users = read_json(USERS_FILE, {})
    return users if isinstance(users, dict) else {}
