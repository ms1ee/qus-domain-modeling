"""System configuration, user accounts and the directory layout."""
import copy
import os
import shutil

from distributed_fs.jsonio import read_json, write_json
from distributed_fs.paths import (
    CLIENTS_DIR,
    CONFIG_DIR,
    LOCKS_DIR,
    LOGS_DIR,
    PERMISSIONS_FILE,
    SERVERS_DIR,
    SYSTEM_CONFIG_FILE,
    TEMP_DIR,
    USERS_FILE,
    server_dir,
)

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 10,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
    "replication_factor": 2,
}


def ensure_layout():
    """Create required directories and default configuration files if missing."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR, LOCKS_DIR):
        os.makedirs(directory, exist_ok=True)
    for server in DEFAULT_SYSTEM_CONFIG["storage_servers"]:
        os.makedirs(server_dir(server), exist_ok=True)
    if not os.path.isfile(USERS_FILE):
        write_json(USERS_FILE, dict(DEFAULT_USERS))
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, copy.deepcopy(DEFAULT_SYSTEM_CONFIG))
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def load_users():
    """Return a mapping of username to password from config/users.json."""
    users = read_json(USERS_FILE, None)
    if isinstance(users, dict):
        return users
    return dict(DEFAULT_USERS)


def load_system_config():
    """Return the system configuration merged over the defaults."""
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config


def cleanup_user_data():
    """Delete contents of servers/, clients/ and logs/. Config is preserved."""
    for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
        if not os.path.isdir(directory):
            continue
        for entry in os.listdir(directory):
            path = os.path.join(directory, entry)
            if os.path.isdir(path) and not os.path.islink(path):
                shutil.rmtree(path, ignore_errors=True)
            else:
                try:
                    os.remove(path)
                except OSError:
                    pass
    ensure_layout()
