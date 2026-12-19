"""System configuration, default users and directory layout management."""
import os
import shutil

from distributed_fs import paths
from distributed_fs.json_store import read_json, write_json_atomic

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(paths.STORAGE_SERVER_NAMES),
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 60,
    "max_file_size": 500 * 1024,
    "replica_count": 2,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}


def ensure_layout():
    """Create all required directories and default configuration files."""
    for directory in (paths.CONFIG_DIR, paths.CLIENTS_DIR, paths.SERVERS_DIR,
                      paths.LOGS_DIR, paths.TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for server_id in paths.STORAGE_SERVER_NAMES:
        os.makedirs(paths.server_dir(server_id), exist_ok=True)
    if not os.path.isfile(paths.USERS_FILE):
        write_json_atomic(paths.USERS_FILE, {"users": DEFAULT_USERS})
    if not os.path.isfile(paths.SYSTEM_CONFIG_FILE):
        write_json_atomic(paths.SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(paths.PERMISSIONS_FILE):
        write_json_atomic(paths.PERMISSIONS_FILE, {})


def load_system_config():
    """Return the system configuration merged with defaults."""
    config = dict(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(paths.SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config


def load_users():
    """Return a mapping of username to password from the user configuration."""
    stored = read_json(paths.USERS_FILE, {})
    users = stored.get("users") if isinstance(stored, dict) else None
    if isinstance(users, dict) and users:
        return dict(users)
    return dict(DEFAULT_USERS)


def cleanup_user_data():
    """Delete user data in servers/, clients/ and logs/ while keeping config/."""
    for directory in (paths.SERVERS_DIR, paths.CLIENTS_DIR, paths.LOGS_DIR):
        if not os.path.isdir(directory):
            continue
        for entry in os.listdir(directory):
            full_path = os.path.join(directory, entry)
            try:
                if os.path.isdir(full_path) and not os.path.islink(full_path):
                    shutil.rmtree(full_path)
                else:
                    os.remove(full_path)
            except OSError:
                pass
    ensure_layout()
    # Permission entries describe deleted user data, so they are reset.
    write_json_atomic(paths.PERMISSIONS_FILE, {})
