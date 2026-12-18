"""Configuration files, JSON helpers and directory layout management."""
import copy
import datetime
import json
import os
import uuid

from distributed_fs import paths

DEFAULT_SYSTEM_CONFIG = {
    "storage_server_count": 2,
    "max_clients": 3,
    "cache_size": 10,            # cache capacity limit (number of cached files)
    "operation_timeout": 30,     # seconds
    "max_file_size": 500 * 1024  # bytes
}

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}


def now_iso():
    """Return the current local time as an ISO string (seconds precision)."""
    return datetime.datetime.now().isoformat(timespec="seconds")


def read_json(path, default):
    """Read a JSON file; return a copy of default if missing or invalid."""
    if not os.path.isfile(path):
        return copy.deepcopy(default)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json_atomic(path, data):
    """Write JSON atomically by writing a temporary file and replacing the target."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    os.replace(tmp_path, path)


def ensure_layout():
    """Create all system directories and default configuration files if missing."""
    directories = (
        paths.CONFIG_DIR,
        paths.CLIENTS_DIR,
        paths.SERVERS_DIR,
        paths.LOGS_DIR,
        paths.TEMP_DIR,
        paths.LOCKS_DIR,
        paths.QUEUE_DIR,
    )
    for directory in directories:
        os.makedirs(directory, exist_ok=True)
    for server in paths.STORAGE_SERVERS:
        os.makedirs(paths.server_dir(server), exist_ok=True)
    if not os.path.isfile(paths.SYSTEM_CONFIG_FILE):
        write_json_atomic(paths.SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(paths.USERS_CONFIG_FILE):
        write_json_atomic(paths.USERS_CONFIG_FILE, DEFAULT_USERS)
    if not os.path.isfile(paths.PERMISSIONS_FILE):
        write_json_atomic(paths.PERMISSIONS_FILE, {})


def load_system_config():
    """Load system parameters, falling back to defaults for missing keys."""
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(paths.SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        for key in DEFAULT_SYSTEM_CONFIG:
            if key in stored:
                try:
                    config[key] = int(stored[key])
                except (TypeError, ValueError):
                    pass
    return config


def load_users():
    """Load the user table: {username: {"password": ...}}."""
    users = read_json(paths.USERS_CONFIG_FILE, DEFAULT_USERS)
    if not isinstance(users, dict):
        return copy.deepcopy(DEFAULT_USERS)
    return users
