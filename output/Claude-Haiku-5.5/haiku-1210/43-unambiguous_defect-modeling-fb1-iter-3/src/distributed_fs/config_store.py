"""Configuration files: users, system parameters and the permission table."""
import json
import os
import time

from distributed_fs import paths

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM = {
    "storage_servers": list(paths.SERVER_NAMES),
    "storage_server_count": len(paths.SERVER_NAMES),
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 512 * 1024,
}


def read_json(path, default=None):
    """Read a JSON file, returning default if it is missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def write_json(path, data):
    """Atomically write JSON data to path."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    for _ in range(10):
        try:
            os.replace(tmp_path, path)
            return
        except PermissionError:
            time.sleep(0.05)
    os.replace(tmp_path, path)


def ensure_default_config():
    """Create default configuration files if they do not exist."""
    os.makedirs(paths.CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(paths.USERS_FILE):
        write_json(paths.USERS_FILE,
                   {name: {"password": pw} for name, pw in DEFAULT_USERS.items()})
    if not os.path.isfile(paths.SYSTEM_FILE):
        write_json(paths.SYSTEM_FILE, dict(DEFAULT_SYSTEM))
    if not os.path.isfile(paths.PERMISSIONS_FILE):
        write_json(paths.PERMISSIONS_FILE, {})


def load_users():
    """Return a mapping username -> password from the user configuration."""
    data = read_json(paths.USERS_FILE, {})
    users = {}
    if isinstance(data, dict):
        for name, info in data.items():
            if isinstance(info, dict):
                users[name] = str(info.get("password", ""))
    return users


def load_system_config():
    """Return system parameters, with defaults for missing keys."""
    config = dict(DEFAULT_SYSTEM)
    stored = read_json(paths.SYSTEM_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config
