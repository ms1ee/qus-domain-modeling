"""System paths, default configuration and JSON helpers."""

import copy
import json
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # .../src
CONFIG_DIR = os.path.join(BASE_DIR, "config")
CLIENTS_DIR = os.path.join(BASE_DIR, "clients")
SERVERS_DIR = os.path.join(BASE_DIR, "servers")
LOGS_DIR = os.path.join(BASE_DIR, "logs")
TEMP_DIR = os.path.join(BASE_DIR, "temp")

SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_CONFIG_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
OPERATION_LOG_FILE = os.path.join(LOGS_DIR, "operations.log")

DEFAULT_STORAGE_SERVERS = ["server1", "server2"]

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(DEFAULT_STORAGE_SERVERS),
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 60,
    "max_file_size": 512000,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}


def client_id_for_process():
    """Unique client identifier for the current process."""
    return f"client_{os.getpid()}"


def load_json(path, default):
    """Load JSON from path, returning a copy of default when missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            text = handle.read()
    except OSError:
        return copy.deepcopy(default)
    if not text.strip():
        return copy.deepcopy(default)
    try:
        return json.loads(text)
    except ValueError:
        return copy.deepcopy(default)


def save_json(path, data):
    """Atomically write data as JSON to path."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    os.replace(tmp_path, path)


def ensure_default_configs():
    """Create default configuration files when they do not exist."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        save_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(USERS_CONFIG_FILE):
        save_json(USERS_CONFIG_FILE, {"users": DEFAULT_USERS})
    if not os.path.isfile(PERMISSIONS_FILE):
        save_json(PERMISSIONS_FILE, {})


def load_system_config():
    """Return the merged system configuration dictionary."""
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = load_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    servers = config.get("storage_servers")
    if not isinstance(servers, list) or not servers:
        servers = list(DEFAULT_STORAGE_SERVERS)
    config["storage_servers"] = [str(s) for s in servers]
    for key in ("max_clients", "cache_size", "operation_timeout", "max_file_size"):
        try:
            config[key] = int(config[key])
        except (TypeError, ValueError):
            config[key] = DEFAULT_SYSTEM_CONFIG[key]
    return config


def ensure_directories(server_ids=None):
    """Create the standard directory layout, including storage servers."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    servers = set(DEFAULT_STORAGE_SERVERS)
    if server_ids:
        servers.update(server_ids)
    for server_id in sorted(servers):
        os.makedirs(os.path.join(SERVERS_DIR, server_id), exist_ok=True)
