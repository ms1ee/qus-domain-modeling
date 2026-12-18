"""System and user configuration handling."""
import os
import shutil

from distributed_fs.paths import (
    CLIENTS_DIR,
    CONFIG_DIR,
    LOGS_DIR,
    PERMISSIONS_FILE,
    SERVER_NAMES,
    SERVERS_DIR,
    SYSTEM_CONFIG_FILE,
    TEMP_DIR,
    USERS_CONFIG_FILE,
    server_dir,
)
from distributed_fs.utils import read_json, write_json

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(SERVER_NAMES),
    "replica_count": 2,
    "max_clients": 3,
    "cache_size": 10,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}


def ensure_directories():
    """Create all required directories if they are missing."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for server in SERVER_NAMES:
        os.makedirs(server_dir(server), exist_ok=True)


def ensure_default_configs():
    """Write default configuration files that do not yet exist."""
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(USERS_CONFIG_FILE):
        write_json(USERS_CONFIG_FILE,
                   {name: {"password": pwd} for name, pwd in DEFAULT_USERS.items()})
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def load_system_config():
    """Load system parameters, falling back to defaults."""
    ensure_default_configs()
    config = dict(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    for key in ("max_clients", "cache_size", "operation_timeout",
                "max_file_size", "replica_count"):
        try:
            config[key] = int(config[key]) if key != "operation_timeout" else float(config[key])
        except (TypeError, ValueError):
            config[key] = DEFAULT_SYSTEM_CONFIG[key]
    return config


def load_users():
    """Return a mapping of username to password from the user configuration."""
    ensure_default_configs()
    data = read_json(USERS_CONFIG_FILE, {})
    users = {}
    if isinstance(data, dict):
        for name, info in data.items():
            if isinstance(info, dict) and "password" in info:
                users[name] = str(info["password"])
    return users


def init_system():
    """Create the directory structure and default configuration."""
    ensure_directories()
    ensure_default_configs()


def cleanup_user_data():
    """Delete user data in servers/, clients/ and logs/; keep config/."""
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
    ensure_directories()
