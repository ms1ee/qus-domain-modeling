"""System, user and permission configuration stored under config/."""
import copy
import os

from distributed_fs.errors import FSError
from distributed_fs.fileutil import read_json, write_json
from distributed_fs.locking import FileLock
from distributed_fs.paths import (
    CONFIG_DIR,
    PERMISSIONS_FILE,
    SERVER_IDS,
    SYSTEM_CONFIG_FILE,
    USERS_FILE,
)
from distributed_fs.permissions import is_valid_level

DEFAULT_USERS = {
    "user1": {"password": "password123", "user_id": "user1"},
    "user2": {"password": "password234", "user_id": "user2"},
    "user3": {"password": "password345", "user_id": "user3"},
}

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(SERVER_IDS),
    "max_clients": 3,
    "cache_capacity": 5,
    "operation_timeout_seconds": 30,
    "max_file_size_kb": 500,
    "replica_count": 2,
}


class ConfigStore:
    def __init__(self):
        os.makedirs(CONFIG_DIR, exist_ok=True)
        if not os.path.exists(USERS_FILE):
            write_json(USERS_FILE, DEFAULT_USERS)
        if not os.path.exists(SYSTEM_CONFIG_FILE):
            write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
        if not os.path.exists(PERMISSIONS_FILE):
            write_json(PERMISSIONS_FILE, {})

    def load_system(self):
        data = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
        stored = read_json(SYSTEM_CONFIG_FILE, {})
        if isinstance(stored, dict):
            data.update(stored)
        return data

    def authenticate(self, username, password):
        users = read_json(USERS_FILE, {})
        record = users.get(username) if isinstance(users, dict) else None
        if not isinstance(record, dict):
            raise FSError("Login failed: user not found.")
        if record.get("password") != password:
            raise FSError("Login failed: incorrect password.")
        return record.get("user_id", username)

    def _permission_lock(self):
        return FileLock(
            "permissions",
            owner="config",
            timeout=5.0,
            stale_after=30.0,
            busy_message="Permission store is busy, please retry later.",
        )

    def get_permission(self, file_id):
        perms = read_json(PERMISSIONS_FILE, {})
        if not isinstance(perms, dict):
            return None
        level = perms.get(file_id)
        return level if is_valid_level(level) else None

    def set_permission(self, file_id, level):
        with self._permission_lock():
            perms = read_json(PERMISSIONS_FILE, {})
            if not isinstance(perms, dict):
                perms = {}
            perms[file_id] = level
            write_json(PERMISSIONS_FILE, perms)

    def remove_permission(self, file_id):
        with self._permission_lock():
            perms = read_json(PERMISSIONS_FILE, {})
            if not isinstance(perms, dict):
                perms = {}
            perms.pop(file_id, None)
            write_json(PERMISSIONS_FILE, perms)
