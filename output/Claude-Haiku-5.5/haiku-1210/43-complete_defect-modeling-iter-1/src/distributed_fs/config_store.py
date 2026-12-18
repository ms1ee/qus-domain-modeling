"""Loading and saving of configuration, user, permission and session files."""

import copy
import os

from distributed_fs import paths
from distributed_fs.jsonio import read_json, write_json

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 512000,
    "replica_count": 2,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}


def ensure_default_config():
    """Create default configuration files when they are missing."""
    os.makedirs(paths.CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(paths.SYSTEM_CONFIG_FILE):
        write_json(paths.SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(paths.USERS_FILE):
        users = {name: {"password": password, "user_id": name}
                 for name, password in DEFAULT_USERS.items()}
        write_json(paths.USERS_FILE, users)
    if not os.path.isfile(paths.PERMISSIONS_FILE):
        write_json(paths.PERMISSIONS_FILE, {})


def load_system_config():
    """Return the system configuration merged over the defaults."""
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(paths.SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config


def find_user_password(username):
    """Return the configured password for username, or None if unknown."""
    users = read_json(paths.USERS_FILE, {})
    if not isinstance(users, dict) or username not in users:
        return None
    entry = users[username]
    if isinstance(entry, dict):
        return entry.get("password")
    if isinstance(entry, str):
        return entry
    return None


def load_permissions():
    """Return the file registry: {file_id: {owner, name, level, ...}}."""
    data = read_json(paths.PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def save_permissions(data):
    write_json(paths.PERMISSIONS_FILE, data)


def load_sessions():
    """Return the shared session table: {session_id: {...}}."""
    data = read_json(paths.SESSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def save_sessions(data):
    write_json(paths.SESSIONS_FILE, data)
