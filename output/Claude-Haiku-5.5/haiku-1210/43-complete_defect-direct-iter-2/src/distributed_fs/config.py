"""Configuration files: users, system parameters and per-file permissions."""
import copy
import os

from distributed_fs import paths
from distributed_fs.fileutil import read_json, write_json_atomic
from distributed_fs.locks import FileLock

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 10,
    "operation_timeout": 30,
    "max_file_size": 512000,
    "replicas": 2,
}


def ensure_default_configs():
    os.makedirs(paths.CONFIG_DIR, exist_ok=True)
    if not os.path.exists(paths.USERS_FILE):
        write_json_atomic(
            paths.USERS_FILE,
            {"users": {name: {"password": pwd} for name, pwd in DEFAULT_USERS.items()}},
        )
    if not os.path.exists(paths.SYSTEM_CONFIG_FILE):
        write_json_atomic(paths.SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM)
    if not os.path.exists(paths.PERMISSIONS_FILE):
        write_json_atomic(paths.PERMISSIONS_FILE, {})


def load_users():
    """Return a mapping of username -> password."""
    data = read_json(paths.USERS_FILE, {"users": {}})
    users = data.get("users", {})
    if not isinstance(users, dict):
        return {}
    return {
        name: info.get("password")
        for name, info in users.items()
        if isinstance(info, dict)
    }


def load_system_config():
    config = copy.deepcopy(DEFAULT_SYSTEM)
    config.update(read_json(paths.SYSTEM_CONFIG_FILE, {}))
    config["storage_servers"] = [str(s) for s in config["storage_servers"]]
    config["max_clients"] = int(config["max_clients"])
    config["cache_size"] = int(config["cache_size"])
    config["operation_timeout"] = float(config["operation_timeout"])
    config["max_file_size"] = int(config["max_file_size"])
    return config


def load_permissions():
    return read_json(paths.PERMISSIONS_FILE, {})


def get_permission(file_id):
    return load_permissions().get(file_id, "private")


def set_permission(file_id, level):
    with FileLock("permissions", timeout=30.0, wait=5.0):
        data = load_permissions()
        data[file_id] = level
        write_json_atomic(paths.PERMISSIONS_FILE, data)


def remove_permission(file_id):
    with FileLock("permissions", timeout=30.0, wait=5.0):
        data = load_permissions()
        if file_id in data:
            del data[file_id]
            write_json_atomic(paths.PERMISSIONS_FILE, data)
