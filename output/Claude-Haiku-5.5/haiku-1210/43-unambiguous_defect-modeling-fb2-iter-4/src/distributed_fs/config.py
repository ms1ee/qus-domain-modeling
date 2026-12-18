"""User and system configuration stored in config/."""
import copy
import os

from distributed_fs.fileio import read_json, write_json
from distributed_fs.paths import PERMISSIONS_FILE, SYSTEM_CONFIG_FILE, USERS_FILE

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "replica_count": 2,
    "max_clients": 3,
    "cache_capacity": 5,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
}


def ensure_default_config():
    if not os.path.isfile(USERS_FILE):
        write_json(USERS_FILE, {"users": DEFAULT_USERS})
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def load_users():
    """Return a mapping username -> password."""
    data = read_json(USERS_FILE, {"users": DEFAULT_USERS})
    users = data.get("users") if isinstance(data, dict) else None
    if not isinstance(users, dict):
        users = DEFAULT_USERS
    return {str(k): str(v) for k, v in users.items()}


def load_system_config():
    cfg = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    data = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(data, dict):
        cfg.update({k: v for k, v in data.items() if k in cfg})
    return cfg
