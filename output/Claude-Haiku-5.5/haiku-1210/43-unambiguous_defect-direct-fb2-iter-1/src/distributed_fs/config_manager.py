"""Reading and writing JSON configuration and state files."""
import copy
import json
import os

from distributed_fs.paths import CONFIG_DIR, PERMISSIONS_FILE, SYSTEM_FILE, USERS_FILE

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 512000,
    "replica_count": 2,
}

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}


def read_json(path, default):
    """Read a JSON file; return a copy of default if missing or unreadable."""
    if not os.path.exists(path):
        return copy.deepcopy(default)
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    """Atomically write data as JSON."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, sort_keys=True)
    os.replace(tmp_path, path)


def ensure_config():
    """Create default configuration files when they do not exist yet."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.exists(SYSTEM_FILE):
        write_json(SYSTEM_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.exists(USERS_FILE):
        write_json(USERS_FILE, {"users": DEFAULT_USERS})
    if not os.path.exists(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def load_system_config():
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config


def load_users():
    data = read_json(USERS_FILE, {"users": DEFAULT_USERS})
    users = data.get("users") if isinstance(data, dict) else None
    if not isinstance(users, dict):
        return copy.deepcopy(DEFAULT_USERS)
    return users
