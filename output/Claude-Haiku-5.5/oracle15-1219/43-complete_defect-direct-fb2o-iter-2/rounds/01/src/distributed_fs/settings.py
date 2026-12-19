"""System configuration, default users and directory layout."""
import os
import shutil

from distributed_fs.paths import (
    CLIENTS_DIR,
    CONFIG_DIR,
    LOCKS_DIR,
    LOGS_DIR,
    PERMISSIONS_FILE,
    SERVERS_DIR,
    SYSTEM_FILE,
    TEMP_DIR,
    USERS_FILE,
)
from distributed_fs.store import load_json, save_json

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
DEFAULT_SERVERS = ("server1", "server2")

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}

DEFAULT_SYSTEM = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "replica_count": 2,
    "max_file_size": 512000,
}


def load_system():
    """Return system settings merged over the defaults."""
    config = dict(DEFAULT_SYSTEM)
    config.update(load_json(SYSTEM_FILE, {}))
    return config


def load_users():
    return load_json(USERS_FILE, {})


def ensure_layout():
    """Create directories and default configuration files when missing."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR, LOCKS_DIR):
        os.makedirs(directory, exist_ok=True)
    if not os.path.exists(USERS_FILE):
        save_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.exists(SYSTEM_FILE):
        save_json(SYSTEM_FILE, DEFAULT_SYSTEM)
    if not os.path.exists(PERMISSIONS_FILE):
        save_json(PERMISSIONS_FILE, {})
    servers = set(DEFAULT_SERVERS) | set(load_system()["storage_servers"])
    for server in sorted(servers):
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)


def clear_directory(path):
    """Delete all contents of a directory but keep the directory itself."""
    if not os.path.isdir(path):
        return
    for entry in os.listdir(path):
        full = os.path.join(path, entry)
        try:
            if os.path.isdir(full) and not os.path.islink(full):
                shutil.rmtree(full, ignore_errors=True)
            else:
                os.remove(full)
        except OSError:
            pass
