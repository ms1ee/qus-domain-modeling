"""System layout creation and configuration file access."""
import copy
import os

from distributed_fs import paths
from distributed_fs.jsonio import read_json, write_json

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}

DEFAULT_SYSTEM = {
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size_kb": 500,
    "total_disk_limit_mb": 100,
    "storage_servers": list(paths.STORAGE_SERVERS),
}


def ensure_layout():
    """Create all system directories and default configuration files."""
    for directory in (
        paths.CONFIG_DIR,
        paths.CLIENTS_DIR,
        paths.SERVERS_DIR,
        paths.LOGS_DIR,
        paths.TEMP_DIR,
    ):
        os.makedirs(directory, exist_ok=True)
    for server_id in paths.STORAGE_SERVERS:
        os.makedirs(paths.server_dir(server_id), exist_ok=True)
    if not os.path.isfile(paths.USERS_FILE):
        write_json(paths.USERS_FILE, copy.deepcopy(DEFAULT_USERS))
    if not os.path.isfile(paths.SYSTEM_CONFIG_FILE):
        write_json(paths.SYSTEM_CONFIG_FILE, copy.deepcopy(DEFAULT_SYSTEM))
    if not os.path.isfile(paths.PERMISSIONS_FILE):
        write_json(paths.PERMISSIONS_FILE, {})


def load_users():
    """Return the user table: {username: {"password": ...}}."""
    data = read_json(paths.USERS_FILE, {})
    return data if isinstance(data, dict) else {}


def load_system_config():
    """Return the merged system configuration dictionary."""
    merged = copy.deepcopy(DEFAULT_SYSTEM)
    stored = read_json(paths.SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        merged.update(stored)
    return merged


def load_permissions():
    """Return the file metadata/permission table keyed by file identifier."""
    data = read_json(paths.PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def save_permissions(data):
    """Persist the file metadata/permission table."""
    write_json(paths.PERMISSIONS_FILE, data)
