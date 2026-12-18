"""System configuration, user configuration and permission configuration files."""
import os

from distributed_fs import fsutil, paths
from distributed_fs.errors import DFSError
from distributed_fs.locking import FileLock

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
}

VALID_PERMISSIONS = ("full", "writable", "readonly", "private")


def ensure_default_config():
    """Create default configuration files when they are missing."""
    os.makedirs(paths.CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(paths.USERS_FILE):
        users = {
            name: {"password": password, "userId": name}
            for name, password in DEFAULT_USERS.items()
        }
        fsutil.write_json_atomic(paths.USERS_FILE, users)
    if not os.path.isfile(paths.SYSTEM_CONFIG_FILE):
        fsutil.write_json_atomic(paths.SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(paths.PERMISSIONS_FILE):
        fsutil.write_json_atomic(paths.PERMISSIONS_FILE, {})


def load_users():
    """Return the user configuration: username -> {password, userId}."""
    ensure_default_config()
    data = fsutil.read_json(paths.USERS_FILE, {})
    return data if isinstance(data, dict) else {}


def load_system_config():
    """Return the system configuration merged with defaults."""
    ensure_default_config()
    config = dict(DEFAULT_SYSTEM_CONFIG)
    stored = fsutil.read_json(paths.SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    config["storage_server_count"] = len(config["storage_servers"])
    return config


def load_permissions():
    """Return the permission map: file_id -> permission level."""
    ensure_default_config()
    data = fsutil.read_json(paths.PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def set_permission(file_id, level):
    """Set (or remove when level is None) the permission of a file."""
    lock = FileLock("permissions", os.getpid(), timeout=DEFAULT_SYSTEM_CONFIG["operation_timeout"])
    if not lock.acquire(wait=5.0):
        raise DFSError("System is busy, please retry later.", 423)
    try:
        perms = load_permissions()
        if level is None:
            perms.pop(file_id, None)
        else:
            perms[file_id] = level
        fsutil.write_json_atomic(paths.PERMISSIONS_FILE, perms)
    finally:
        lock.release()
