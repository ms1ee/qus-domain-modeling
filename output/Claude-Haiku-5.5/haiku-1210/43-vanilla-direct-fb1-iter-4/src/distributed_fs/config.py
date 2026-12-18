"""Shared paths, default configuration and JSON persistence helpers."""
import copy
import json
import os
import threading
import time

from distributed_fs.errors import FileBusy
from distributed_fs.filelock import FileLock, LockTimeout

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # src/

CONFIG_DIR = os.path.join(BASE_DIR, "config")
CLIENTS_DIR = os.path.join(BASE_DIR, "clients")
SERVERS_DIR = os.path.join(BASE_DIR, "servers")
LOGS_DIR = os.path.join(BASE_DIR, "logs")
TEMP_DIR = os.path.join(BASE_DIR, "temp")

LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
MAX_FILE_BYTES = 500 * 1024
SERVER_NAMES = ("server1", "server2")

OPERATION_TIMEOUT_SECONDS = 30
LOCK_TIMEOUT_SECONDS = 10.0

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}

DEFAULT_SYSTEM = {
    "storage_servers": list(SERVER_NAMES),
    "replicas": 2,
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": OPERATION_TIMEOUT_SECONDS,
}


def ensure_directories():
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for server in SERVER_NAMES:
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)


def ensure_config_files():
    ensure_directories()
    if not os.path.exists(USERS_FILE):
        save_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.exists(SYSTEM_FILE):
        save_json(SYSTEM_FILE, DEFAULT_SYSTEM)
    if not os.path.exists(PERMISSIONS_FILE):
        save_json(PERMISSIONS_FILE, {})


def load_system_config():
    cfg = copy.deepcopy(DEFAULT_SYSTEM)
    cfg.update(load_json(SYSTEM_FILE, {}))
    return cfg


def load_json(path, default=None):
    fallback = copy.deepcopy(default) if default is not None else {}
    if not os.path.exists(path):
        return fallback
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return fallback


def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    for attempt in range(5):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(0.05)


def update_json(path, mutator, default=None, lock_name=None):
    """Atomically load, mutate and save a JSON file under an inter-process lock."""
    name = lock_name or os.path.basename(path)
    lock = FileLock(
        os.path.join(TEMP_DIR, f"{name}.lock"),
        timeout=LOCK_TIMEOUT_SECONDS,
        stale_after=OPERATION_TIMEOUT_SECONDS,
    )
    try:
        with lock:
            data = load_json(path, default)
            result = mutator(data)
            save_json(path, data)
            return result
    except LockTimeout:
        raise FileBusy("Resource is busy. Please retry later.")
