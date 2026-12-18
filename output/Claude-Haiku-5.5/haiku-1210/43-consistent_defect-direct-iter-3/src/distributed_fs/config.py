"""Paths, default configuration and JSON helpers."""

import copy
import json
import os
import tempfile

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_CONFIG_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")

SYSTEM_LOG_FILE = os.path.join(LOGS_DIR, "system.log")
OPERATIONS_LOG_FILE = os.path.join(LOGS_DIR, "operations.log")

SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
SESSIONS_LOCK_FILE = os.path.join(TEMP_DIR, "sessions.lock")
PERMISSIONS_LOCK_FILE = os.path.join(TEMP_DIR, "permissions.lock")

DEFAULT_SYSTEM_CONFIG = {
    "servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 60,
    "max_file_size": 500 * 1024,
}

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}


def load_json(path, default):
    """Load JSON from path, returning a deep copy of default on any failure."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def save_json(path, data):
    """Atomically write data as JSON (write to temp file, then replace)."""
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=directory, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp_path, path)
    except BaseException:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def load_system_config():
    """Return the system configuration merged with defaults."""
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    loaded = load_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(loaded, dict):
        config.update(loaded)
    config["max_clients"] = int(config["max_clients"])
    config["cache_size"] = int(config["cache_size"])
    config["operation_timeout"] = float(config["operation_timeout"])
    config["max_file_size"] = int(config["max_file_size"])
    config["servers"] = [str(s) for s in config["servers"]]
    return config


def load_users():
    """Return a mapping of username -> password from the user configuration."""
    data = load_json(USERS_CONFIG_FILE, DEFAULT_USERS)
    users = {}
    if isinstance(data, dict):
        for name, value in data.items():
            if isinstance(value, dict):
                users[str(name)] = str(value.get("password", ""))
            else:
                users[str(name)] = str(value)
    return users


def ensure_directories():
    """Create all system directories and default configuration files if missing.

    Existing configuration files are never overwritten.
    """
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        save_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(USERS_CONFIG_FILE):
        save_json(USERS_CONFIG_FILE, DEFAULT_USERS)
    if not os.path.isfile(PERMISSIONS_FILE):
        save_json(PERMISSIONS_FILE, {})
    for server in load_system_config()["servers"]:
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)
