"""Loads and stores configuration files in config/."""
import os

from distributed_fs.json_store import read_json, write_json_atomic
from distributed_fs.paths import CONFIG_DIR, SERVER_NAMES

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")

DEFAULT_USERS = {
    "user1": {"password": "password123", "user_id": "user1"},
    "user2": {"password": "password234", "user_id": "user2"},
    "user3": {"password": "password345", "user_id": "user3"},
}

DEFAULT_SYSTEM = {
    "storage_servers": list(SERVER_NAMES),
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 60,
    "max_file_size": 512000,
}


class ConfigManager:
    def ensure_defaults(self):
        os.makedirs(CONFIG_DIR, exist_ok=True)
        if not os.path.exists(USERS_FILE):
            write_json_atomic(USERS_FILE, DEFAULT_USERS)
        if not os.path.exists(SYSTEM_FILE):
            write_json_atomic(SYSTEM_FILE, DEFAULT_SYSTEM)
        if not os.path.exists(PERMISSIONS_FILE):
            write_json_atomic(PERMISSIONS_FILE, {})

    def load_users(self):
        users = read_json(USERS_FILE, None)
        if not isinstance(users, dict):
            return dict(DEFAULT_USERS)
        return users

    def load_system(self):
        data = read_json(SYSTEM_FILE, {})
        config = dict(DEFAULT_SYSTEM)
        if isinstance(data, dict):
            config.update(data)
        config["storage_servers"] = list(SERVER_NAMES)
        for key in ("max_clients", "cache_size", "operation_timeout", "max_file_size"):
            config[key] = int(config[key])
        return config

    def load_permissions(self):
        data = read_json(PERMISSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def save_permissions(self, permissions):
        write_json_atomic(PERMISSIONS_FILE, permissions)
