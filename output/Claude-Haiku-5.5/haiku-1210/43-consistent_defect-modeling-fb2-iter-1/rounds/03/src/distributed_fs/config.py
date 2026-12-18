"""System and user configuration files stored in config/."""

import copy
import os

from distributed_fs import paths
from distributed_fs.jsonio import read_json, write_json

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 60,
    "max_file_size": 512000,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}


def _users_document(users):
    return {"users": {name: {"password": password} for name, password in users.items()}}


def ensure_default_configs():
    if not os.path.isfile(paths.SYSTEM_CONFIG_FILE):
        write_json(paths.SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(paths.USERS_FILE):
        write_json(paths.USERS_FILE, _users_document(DEFAULT_USERS))


def load_system_config():
    stored = read_json(paths.SYSTEM_CONFIG_FILE, {})
    cfg = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    if isinstance(stored, dict):
        for key in cfg:
            if key in stored:
                cfg[key] = stored[key]
    cfg["storage_servers"] = [str(name) for name in cfg["storage_servers"]]
    cfg["max_clients"] = int(cfg["max_clients"])
    cfg["cache_size"] = int(cfg["cache_size"])
    cfg["operation_timeout"] = int(cfg["operation_timeout"])
    cfg["max_file_size"] = int(cfg["max_file_size"])
    return cfg


def load_users():
    stored = read_json(paths.USERS_FILE, {})
    section = stored.get("users", {}) if isinstance(stored, dict) else {}
    users = {}
    if isinstance(section, dict):
        for name, info in section.items():
            if isinstance(info, dict) and "password" in info:
                users[str(name)] = str(info["password"])
    if not users:
        users = dict(DEFAULT_USERS)
    return users
