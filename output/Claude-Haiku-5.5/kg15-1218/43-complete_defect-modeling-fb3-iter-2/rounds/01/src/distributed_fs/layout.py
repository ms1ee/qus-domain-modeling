"""Shared paths, default configuration and small file helpers."""

import hashlib
import json
import os
import shutil
import time
import uuid
from datetime import datetime

# src/ directory: parent of the distributed_fs package.
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CONFIG_DIR = os.path.join(BASE_DIR, "config")
CLIENTS_DIR = os.path.join(BASE_DIR, "clients")
SERVERS_DIR = os.path.join(BASE_DIR, "servers")
LOGS_DIR = os.path.join(BASE_DIR, "logs")
TEMP_DIR = os.path.join(BASE_DIR, "temp")
# Operation queue files are written directly into temp/ and stay there
# after the operation completes.
QUEUE_DIR = TEMP_DIR
LOCK_DIR = os.path.join(TEMP_DIR, "locks")

LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
SESSION_FILE = os.path.join(TEMP_DIR, "sessions.json")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
ACCESS_FILE = os.path.join(CONFIG_DIR, "access.json")

SERVER_NAMES = ("server1", "server2")

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(SERVER_NAMES),
    "max_clients": 3,
    "cache_size": 10,
    "operation_timeout": 30,
    "max_file_size": 512000,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}


def now_iso():
    return datetime.now().isoformat(timespec="seconds")


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def _replace_with_retry(source, destination):
    last_error = None
    for _ in range(10):
        try:
            os.replace(source, destination)
            return
        except PermissionError as exc:
            last_error = exc
            time.sleep(0.05)
    raise last_error


def write_bytes_atomic(path, data):
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{uuid.uuid4().hex}.tmp"
    try:
        with open(tmp_path, "wb") as handle:
            handle.write(data)
        _replace_with_retry(tmp_path, path)
    except OSError:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def write_json(path, data):
    write_bytes_atomic(path, json.dumps(data, indent=2, sort_keys=True).encode("utf-8"))


def read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def _default_users():
    return {"users": [{"username": name, "password": pwd} for name, pwd in DEFAULT_USERS.items()]}


def ensure_layout():
    """Create the directory layout and default configuration files if missing."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, LOGS_DIR, TEMP_DIR, LOCK_DIR):
        os.makedirs(directory, exist_ok=True)
    if not os.path.isdir(SERVERS_DIR):
        os.makedirs(SERVERS_DIR, exist_ok=True)
        for name in SERVER_NAMES:
            os.makedirs(os.path.join(SERVERS_DIR, name), exist_ok=True)
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(USERS_FILE):
        write_json(USERS_FILE, _default_users())
    if not os.path.isfile(ACCESS_FILE):
        write_json(ACCESS_FILE, {})


def init_system():
    """Implements the 'init' command: create all required directories."""
    ensure_layout()
    os.makedirs(SERVERS_DIR, exist_ok=True)
    for name in SERVER_NAMES:
        os.makedirs(os.path.join(SERVERS_DIR, name), exist_ok=True)


def cleanup_user_data():
    """Delete user data (contents of servers/, clients/, logs/); keep config/."""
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
    init_system()
