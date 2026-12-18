"""System configuration, user credentials and permission records."""
import copy
import os

from distributed_fs import paths
from distributed_fs.filelock import FileLock
from distributed_fs.paths import read_json, write_json

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM = {
    "servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 60,
    "max_file_size": 512000,
    "replicas": 2,
}

_PERMISSION_LOCK = "permissions"


def ensure_default_config():
    """Create default configuration files if they are missing."""
    os.makedirs(paths.CONFIG_DIR, exist_ok=True)
    if not os.path.exists(paths.USERS_FILE):
        write_json(
            paths.USERS_FILE,
            {name: {"password": pwd} for name, pwd in DEFAULT_USERS.items()},
        )
    if not os.path.exists(paths.SYSTEM_CONFIG_FILE):
        write_json(paths.SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM)
    if not os.path.exists(paths.PERMISSIONS_FILE):
        write_json(paths.PERMISSIONS_FILE, {})


def load_users():
    """Return a mapping of username -> password."""
    data = read_json(paths.USERS_FILE, {})
    users = {}
    if isinstance(data, dict):
        for name, info in data.items():
            if isinstance(info, dict) and "password" in info:
                users[name] = str(info["password"])
    return users


def load_system_config():
    """Return system parameters merged over the defaults."""
    cfg = copy.deepcopy(DEFAULT_SYSTEM)
    stored = read_json(paths.SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        cfg.update(stored)
    for key in ("max_clients", "cache_size", "operation_timeout", "max_file_size", "replicas"):
        cfg[key] = int(cfg[key])
    return cfg


def load_permissions():
    data = read_json(paths.PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def get_permission(file_id):
    """Return the permission record ({'owner', 'level'}) for a file, or None."""
    entry = load_permissions().get(file_id)
    return entry if isinstance(entry, dict) else None


def set_permission(file_id, owner, level):
    with FileLock(_PERMISSION_LOCK, wait=10.0):
        perms = load_permissions()
        perms[file_id] = {"owner": owner, "level": level}
        write_json(paths.PERMISSIONS_FILE, perms)


def remove_permission(file_id):
    with FileLock(_PERMISSION_LOCK, wait=10.0):
        perms = load_permissions()
        perms.pop(file_id, None)
        write_json(paths.PERMISSIONS_FILE, perms)


def reset_permissions():
    with FileLock(_PERMISSION_LOCK, wait=10.0):
        write_json(paths.PERMISSIONS_FILE, {})
