"""System, user and permission configuration files stored in config/."""
import os

from distributed_fs.paths import CONFIG_DIR, PERMISSIONS_FILE, SYSTEM_FILE, USERS_FILE
from distributed_fs.utils import read_json, write_json

DEFAULT_USERS = {"user1": "password123", "user2": "password234", "user3": "password345"}

DEFAULT_SYSTEM = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_capacity": 5,
    "operation_timeout": 30,
    "max_file_size": 512000,
}


def ensure_default_config():
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(USERS_FILE):
        write_json(USERS_FILE, {"users": {u: {"password": p} for u, p in DEFAULT_USERS.items()}})
    if not os.path.isfile(SYSTEM_FILE):
        write_json(SYSTEM_FILE, DEFAULT_SYSTEM)
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def load_users():
    data = read_json(USERS_FILE, {})
    users = data.get("users", {}) if isinstance(data, dict) else {}
    result = {}
    for name, rec in users.items():
        if isinstance(rec, dict):
            result[name] = str(rec.get("password", ""))
        else:
            result[name] = str(rec)
    return result


def load_system_config():
    data = read_json(SYSTEM_FILE, {})
    merged = dict(DEFAULT_SYSTEM)
    if isinstance(data, dict):
        merged.update(data)
    merged["storage_servers"] = list(merged["storage_servers"])
    return merged
