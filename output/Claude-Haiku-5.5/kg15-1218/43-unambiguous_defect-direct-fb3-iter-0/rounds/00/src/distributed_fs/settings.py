"""System configuration: users, system parameters and locked JSON updates."""
import copy
import os

from distributed_fs import jsonio, paths
from distributed_fs.locks import FileLock

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM = {
    "storage_servers": ["server1", "server2"],
    "replicas": 2,
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
    "permission_levels": ["full", "writable", "readonly", "private"],
}


def ensure_config():
    """Create default configuration files if they are missing."""
    os.makedirs(paths.CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(paths.USERS_FILE):
        jsonio.write_json(paths.USERS_FILE, {"users": DEFAULT_USERS})
    if not os.path.isfile(paths.SYSTEM_FILE):
        jsonio.write_json(paths.SYSTEM_FILE, DEFAULT_SYSTEM)
    if not os.path.isfile(paths.PERMISSIONS_FILE):
        jsonio.write_json(paths.PERMISSIONS_FILE, {})


def load_users():
    """Return a mapping of username -> password from config/users.json."""
    data = jsonio.read_json(paths.USERS_FILE, {})
    users = data.get("users") if isinstance(data, dict) else None
    if not isinstance(users, dict):
        return dict(DEFAULT_USERS)
    return dict(users)


def load_system():
    """Return the system configuration (defaults overridden by system.json)."""
    config = copy.deepcopy(DEFAULT_SYSTEM)
    data = jsonio.read_json(paths.SYSTEM_FILE, {})
    if isinstance(data, dict):
        config.update(data)
    return config


def update_json(path, default, lock_name, mutate, timeout=30.0):
    """Read-modify-write a JSON file while holding the named file lock.

    mutate(data) may modify data in place and returns a value that is passed back.
    Raises LockBusy if the lock cannot be obtained within timeout seconds.
    """
    with FileLock(lock_name, timeout=timeout, wait=timeout):
        data = jsonio.read_json(path, default)
        result = mutate(data)
        jsonio.write_json(path, data)
        return result
