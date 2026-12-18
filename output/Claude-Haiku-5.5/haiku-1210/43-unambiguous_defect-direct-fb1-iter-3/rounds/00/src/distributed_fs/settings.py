"""System configuration and user configuration (config/ directory)."""
import os
from copy import deepcopy

from distributed_fs.jsonio import read_json, write_json
from distributed_fs.paths import (
    CONFIG_DIR,
    PERMISSIONS_FILE,
    SERVER_NAMES,
    SYSTEM_CONFIG_FILE,
    USERS_FILE,
)

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(SERVER_NAMES),
    "replica_count": 2,
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}


def ensure_config():
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(USERS_FILE):
        write_json(USERS_FILE, {"users": {n: {"password": p} for n, p in DEFAULT_USERS.items()}})
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def load_system_config():
    cfg = deepcopy(DEFAULT_SYSTEM_CONFIG)
    data = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(data, dict):
        cfg.update(data)
    # The storage server layout is fixed to two servers.
    cfg["storage_servers"] = list(SERVER_NAMES)
    for key in ("replica_count", "max_clients", "cache_size", "operation_timeout", "max_file_size"):
        try:
            cfg[key] = int(cfg[key])
        except (TypeError, ValueError):
            cfg[key] = DEFAULT_SYSTEM_CONFIG[key]
    return cfg


def load_users():
    """Return a mapping username -> password loaded from config/users.json."""
    data = read_json(USERS_FILE, {})
    users = data.get("users") if isinstance(data, dict) else None
    if not isinstance(users, dict):
        return dict(DEFAULT_USERS)
    result = {}
    for name, info in users.items():
        if isinstance(info, dict):
            result[name] = str(info.get("password", ""))
    return result
