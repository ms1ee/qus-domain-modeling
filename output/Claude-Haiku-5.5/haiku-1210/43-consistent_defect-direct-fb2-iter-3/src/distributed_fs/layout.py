"""Directory layout, default configuration, initialization and cleanup."""
import os
import shutil

from distributed_fs.jsonstore import load_json, save_json
from distributed_fs.paths import (
    CLIENTS_DIR,
    CONFIG_DIR,
    LOGS_DIR,
    PERMISSIONS_FILE,
    SERVERS_DIR,
    SYSTEM_FILE,
    TEMP_DIR,
    USERS_FILE,
)

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 60,
    "max_file_size": 512000,
}


def load_system_config():
    config = dict(DEFAULT_SYSTEM)
    loaded = load_json(SYSTEM_FILE, {})
    if isinstance(loaded, dict):
        config.update(loaded)
    return config


def ensure_layout():
    """Create all required directories and default configuration files if absent."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    if not os.path.exists(SYSTEM_FILE):
        save_json(SYSTEM_FILE, DEFAULT_SYSTEM)
    if not os.path.exists(USERS_FILE):
        save_json(USERS_FILE, {"users": DEFAULT_USERS})
    if not os.path.exists(PERMISSIONS_FILE):
        save_json(PERMISSIONS_FILE, {})
    servers = set(DEFAULT_SYSTEM["storage_servers"]) | {"server1", "server2"}
    servers.update(load_system_config().get("storage_servers", []))
    for server in sorted(servers):
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)


def init_system():
    ensure_layout()
    return "System initialized."


def cleanup_system():
    """Delete user data in servers/, clients/ and logs/. Configuration is preserved."""
    for base in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
        if not os.path.isdir(base):
            continue
        for entry in os.listdir(base):
            path = os.path.join(base, entry)
            if os.path.isdir(path) and not os.path.islink(path):
                shutil.rmtree(path, ignore_errors=True)
            else:
                try:
                    os.remove(path)
                except OSError:
                    pass
    ensure_layout()
    return "System cleaned up."
