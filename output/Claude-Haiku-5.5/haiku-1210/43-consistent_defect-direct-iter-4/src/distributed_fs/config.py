"""Shared paths, default configuration, JSON helpers and cross-process locks."""
import copy
import json
import os
import threading
import time
from contextlib import contextmanager

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)
CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

SERVER_NAMES = ("server1", "server2")

SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
FILE_INDEX_FILE = os.path.join(CONFIG_DIR, "file_index.json")

DEFAULT_SYSTEM_CONFIG = {
    "servers": list(SERVER_NAMES),
    "replicas": 2,
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 60,
    "max_file_size": 512000,
}

DEFAULT_USERS = {
    "users": {
        "user1": {"password": "password123"},
        "user2": {"password": "password234"},
        "user3": {"password": "password345"},
    }
}


def client_id_for_process():
    """Client identifier derived from the current process."""
    return f"client_{os.getpid()}"


def ensure_dirs():
    """Create all system directories (idempotent)."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for server in SERVER_NAMES:
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)


def ensure_default_configs():
    """Create default configuration files if they are missing."""
    ensure_dirs()
    if not os.path.exists(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.exists(USERS_FILE):
        write_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.exists(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})
    if not os.path.exists(FILE_INDEX_FILE):
        write_json(FILE_INDEX_FILE, {})


def load_system_config():
    """Return system parameters merged over the defaults."""
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config


def load_users():
    """Return mapping username -> {"password": ...}."""
    data = read_json(USERS_FILE, DEFAULT_USERS)
    users = data.get("users", {}) if isinstance(data, dict) else {}
    return users if isinstance(users, dict) else {}


def read_json(path, default):
    """Read JSON; return a copy of default when missing or unreadable."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (FileNotFoundError, json.JSONDecodeError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    """Atomically write JSON data to path."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, sort_keys=True)
    os.replace(tmp_path, path)


@contextmanager
def file_lock(name):
    """Exclusive inter-process lock identified by a resource name."""
    os.makedirs(TEMP_DIR, exist_ok=True)
    path = os.path.join(TEMP_DIR, f"{name}.lock")
    handle = open(path, "a+b")
    try:
        _lock_handle(handle)
        try:
            yield
        finally:
            _unlock_handle(handle)
    finally:
        handle.close()


def _lock_handle(handle):
    if os.name == "nt":
        import msvcrt
        handle.seek(0)
        while True:
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
                return
            except OSError:
                time.sleep(0.05)
    import fcntl
    fcntl.flock(handle.fileno(), fcntl.LOCK_EX)


def _unlock_handle(handle):
    if os.name == "nt":
        import msvcrt
        handle.seek(0)
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        return
    import fcntl
    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
