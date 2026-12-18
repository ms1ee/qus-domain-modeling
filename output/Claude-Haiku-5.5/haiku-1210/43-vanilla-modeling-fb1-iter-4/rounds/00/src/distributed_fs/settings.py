"""System configuration, user accounts and permission records."""
import hmac
import os

from distributed_fs.errors import FsError
from distributed_fs.jsonio import read_json, write_json
from distributed_fs.locking import FileLock
from distributed_fs.paths import (
    CONFIG_DIR,
    PERMISSIONS_FILE,
    SERVER_NAMES,
    SYSTEM_CONFIG_FILE,
    USERS_FILE,
)

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(SERVER_NAMES),
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "replica_count": 2,
    "max_file_size": 500 * 1024,
}


def ensure_config():
    """Create default configuration files if they are missing."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(USERS_FILE):
        write_json(USERS_FILE, {"users": dict(DEFAULT_USERS)})
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, dict(DEFAULT_SYSTEM_CONFIG))
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def load_users():
    """Return a mapping username -> password from the user configuration."""
    data = read_json(USERS_FILE, None)
    users = data.get("users") if isinstance(data, dict) else None
    if not isinstance(users, dict):
        return dict(DEFAULT_USERS)
    result = {}
    for name, value in users.items():
        if isinstance(value, dict):
            value = value.get("password")
        if value is not None:
            result[str(name)] = str(value)
    return result


def authenticate(username, password):
    """Check the username and password against the configuration."""
    expected = load_users().get(username)
    if expected is None:
        return False
    return hmac.compare_digest(expected, str(password))


def load_system_config():
    """Return system configuration merged with defaults."""
    config = dict(DEFAULT_SYSTEM_CONFIG)
    data = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(data, dict):
        config.update(data)
    return config


def load_permissions():
    """Return the permission table: file identifier -> permission level."""
    data = read_json(PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def get_permission(file_id):
    """Return the permission level stored for file_id, or None."""
    return load_permissions().get(file_id)


def _update_permissions(mutator):
    lock = FileLock("permissions", owner="config")
    if not lock.acquire(wait_seconds=5.0):
        raise FsError("Permission store is busy. Please retry later.")
    try:
        data = load_permissions()
        mutator(data)
        write_json(PERMISSIONS_FILE, data)
    finally:
        lock.release()


def set_permission(file_id, level):
    """Store the permission level of a file."""
    _update_permissions(lambda data: data.__setitem__(file_id, level))


def remove_permission(file_id):
    """Remove the permission record of a file."""
    _update_permissions(lambda data: data.pop(file_id, None))
