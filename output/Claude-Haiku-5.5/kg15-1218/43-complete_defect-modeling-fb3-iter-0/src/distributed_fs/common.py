"""Shared paths, constants, errors, JSON/text helpers, layout setup and operation logging."""

import datetime
import hashlib
import json
import os
import shutil
import tempfile

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SYSTEM_FILE = os.path.join(CONFIG_DIR, "system.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
OPERATIONS_LOG = os.path.join(LOGS_DIR, "operations.log")

STORAGE_SERVERS = ("server1", "server2")
PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
MAX_FILE_SIZE = 500 * 1024
MAX_NAME_LENGTH = 100
INVALID_NAME_CHARS = '/\\:*?"<>|'

DEFAULT_USERS = {
    "user1": {"password": "password123", "user_id": "user1"},
    "user2": {"password": "password234", "user_id": "user2"},
    "user3": {"password": "password345", "user_id": "user3"},
}

DEFAULT_SYSTEM = {
    "storage_server_count": len(STORAGE_SERVERS),
    "storage_servers": list(STORAGE_SERVERS),
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": MAX_FILE_SIZE,
}


class FSError(Exception):
    """An error that is reported to the user as a message."""


def now_str():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def read_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return json.loads(json.dumps(default))


def write_text_atomic(path, text):
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".tmp_", suffix=".part")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        os.replace(tmp_path, path)
    except BaseException:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def write_json_atomic(path, data):
    write_text_atomic(path, json.dumps(data, indent=2, sort_keys=True))


def read_text(path):
    with open(path, "r", encoding="utf-8", newline="") as fh:
        return fh.read()


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def validate_file_name(name):
    if (
        not name
        or len(name) > MAX_NAME_LENGTH
        or name in (".", "..")
        or name.startswith(".")
        or any(ch in INVALID_NAME_CHARS for ch in name)
        or any(ord(ch) < 32 for ch in name)
    ):
        raise FSError("Invalid file name.")


def ensure_layout():
    """Create all required directories and default configuration files (never overwrites)."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for server in STORAGE_SERVERS:
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)
    defaults = {
        USERS_FILE: DEFAULT_USERS,
        PERMISSIONS_FILE: {},
        SYSTEM_FILE: DEFAULT_SYSTEM,
    }
    for path, data in defaults.items():
        if not os.path.exists(path):
            write_json_atomic(path, data)


def cleanup_user_data():
    """Delete contents of servers/, clients/ and logs/; configuration in config/ is preserved."""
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


def log_operation(user_id, operation, target, result, detail=""):
    """Append one entry to logs/operations.log."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    line = (
        f"{now_str()} | user={user_id or '-'} | operation={operation} | "
        f"target={target or '-'} | result={result} | detail={detail or '-'}\n"
    )
    with open(OPERATIONS_LOG, "a", encoding="utf-8") as fh:
        fh.write(line)
