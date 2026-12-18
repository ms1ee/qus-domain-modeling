"""System configuration, user configuration, JSON helpers and directory layout."""
import copy
import json
import os
import shutil
import uuid

from .paths import (
    CLIENTS_DIR,
    CONFIG_DIR,
    INDEX_FILE,
    LOCKS_DIR,
    LOGS_DIR,
    SERVER_NAMES,
    SERVERS_DIR,
    SYSTEM_CONFIG_FILE,
    TEMP_DIR,
    USERS_CONFIG_FILE,
)

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(SERVER_NAMES),
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size_kb": 500,
    "replication_factor": 2,
}

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}


def read_json(path, default=None):
    """Read a JSON file; return a copy of default when missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    """Atomically write JSON data to path (temp file + os.replace)."""
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    tmp_path = os.path.join(directory, f".{os.path.basename(path)}.{uuid.uuid4().hex}.tmp")
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    os.replace(tmp_path, path)


def load_system_config():
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config


def load_users():
    users = read_json(USERS_CONFIG_FILE, DEFAULT_USERS)
    if not isinstance(users, dict):
        return copy.deepcopy(DEFAULT_USERS)
    return users


def ensure_layout():
    """Create all system directories and default configuration files if missing."""
    directories = [CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR, LOCKS_DIR]
    directories.extend(os.path.join(SERVERS_DIR, name) for name in SERVER_NAMES)
    for directory in directories:
        os.makedirs(directory, exist_ok=True)
    if not os.path.isfile(USERS_CONFIG_FILE):
        write_json(USERS_CONFIG_FILE, DEFAULT_USERS)
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)


def _remove_path(path):
    try:
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path, ignore_errors=True)
        elif os.path.lexists(path):
            os.remove(path)
    except OSError:
        pass


def cleanup_data():
    """Delete user data (servers/, clients/, logs/ contents and file index); keep config/."""
    for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
        if not os.path.isdir(directory):
            continue
        for entry in os.listdir(directory):
            _remove_path(os.path.join(directory, entry))
    if os.path.exists(INDEX_FILE):
        _remove_path(INDEX_FILE)
    ensure_layout()
