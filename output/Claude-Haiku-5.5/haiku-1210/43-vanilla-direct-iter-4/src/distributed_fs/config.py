"""Shared paths, constants, configuration defaults and small helpers."""

import copy
import json
import os
import re
import tempfile
import time

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(PACKAGE_DIR)  # src/

CONFIG_DIR = os.path.join(BASE_DIR, "config")
CLIENTS_DIR = os.path.join(BASE_DIR, "clients")
SERVERS_DIR = os.path.join(BASE_DIR, "servers")
LOGS_DIR = os.path.join(BASE_DIR, "logs")
TEMP_DIR = os.path.join(BASE_DIR, "temp")
LOCKS_DIR = os.path.join(TEMP_DIR, "locks")

LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")

SERVER_NAMES = ("server1", "server2")
PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
OP_TIMEOUT = 30
MAX_FILE_BYTES = 500 * 1024
FILE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")

DEFAULT_USERS = {
    "users": {
        "user1": {"password": "password123"},
        "user2": {"password": "password234"},
        "user3": {"password": "password345"},
    }
}

DEFAULT_SYSTEM = {
    "storage_servers": list(SERVER_NAMES),
    "replica_count": 2,
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": OP_TIMEOUT,
    "max_file_size": MAX_FILE_BYTES,
}


class FSError(Exception):
    """User-facing error; the message is printed as-is."""


def make_identifier(owner, name):
    return f"{owner}_{name}"


def validate_file_name(name):
    if not name or not FILE_NAME_RE.match(name):
        raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-' (max 128 chars).")


def now_str():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def read_json(path, default):
    last_error = None
    for _ in range(3):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except ValueError:
            break
        except OSError as exc:
            last_error = exc
            time.sleep(0.02)
    return copy.deepcopy(default)


def write_text_atomic(path, text):
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".tmp_", suffix=".part")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.replace(tmp_path, path)
    except BaseException:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def write_json(path, data):
    write_text_atomic(path, json.dumps(data, indent=2, sort_keys=True))


def load_system_config():
    cfg = copy.deepcopy(DEFAULT_SYSTEM)
    loaded = read_json(SYSTEM_FILE, {})
    if isinstance(loaded, dict):
        cfg.update(loaded)
    return cfg


def ensure_layout():
    """Create the directory structure and default configuration files if missing."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR, LOCKS_DIR):
        os.makedirs(directory, exist_ok=True)
    for name in SERVER_NAMES:
        os.makedirs(os.path.join(SERVERS_DIR, name), exist_ok=True)
    if not os.path.exists(USERS_FILE):
        write_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.exists(SYSTEM_FILE):
        write_json(SYSTEM_FILE, DEFAULT_SYSTEM)
    if not os.path.exists(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {"files": {}})
