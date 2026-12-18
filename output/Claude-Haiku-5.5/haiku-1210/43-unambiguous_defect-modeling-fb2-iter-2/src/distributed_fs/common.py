"""Shared paths, JSON helpers, operation logging, file locking and error types."""

import copy
import datetime
import json
import os
import re
import time
import uuid

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CONFIG_DIR = os.path.join(BASE_DIR, "config")
CLIENTS_DIR = os.path.join(BASE_DIR, "clients")
SERVERS_DIR = os.path.join(BASE_DIR, "servers")
LOGS_DIR = os.path.join(BASE_DIR, "logs")
TEMP_DIR = os.path.join(BASE_DIR, "temp")

SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
INDEX_FILE = os.path.join(SERVERS_DIR, "file_index.json")
LOG_FILE = os.path.join(LOGS_DIR, "operations.log")

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
SERVER_NAMES = ("server1", "server2")
MAX_FILE_NAME_LENGTH = 128
BUSY_MESSAGE = "File is being written by another process, please retry later."

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 512000,
    "replica_count": 2,
}

DEFAULT_USERS = {
    "user1": {"password": "password123", "user_id": "user1"},
    "user2": {"password": "password234", "user_id": "user2"},
    "user3": {"password": "password345", "user_id": "user3"},
}


class OperationError(Exception):
    """User-facing operation failure."""


class LockBusyError(OperationError):
    """Raised when a lock cannot be acquired."""


def now_iso():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def ensure_directories():
    for path in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(path, exist_ok=True)
    for name in SERVER_NAMES:
        os.makedirs(os.path.join(SERVERS_DIR, name), exist_ok=True)


def read_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
    os.replace(tmp_path, path)


def ensure_json(path, default):
    if not os.path.exists(path):
        write_json(path, default)


def _log_field(value):
    if value is None or value == "":
        value = "-"
    return str(value).replace("\n", " ").replace("|", "/")


def append_log(user_id, operation, target="-", permission="-", verification="-", result="-"):
    """Append one entry to logs/operations.log."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    line = " | ".join([
        f"time={now_iso()}",
        f"user={_log_field(user_id)}",
        f"op={_log_field(operation)}",
        f"target={_log_field(target)}",
        f"permission={_log_field(permission)}",
        f"verification={_log_field(verification)}",
        f"result={_log_field(result)}",
    ]) + "\n"
    with open(LOG_FILE, "a", encoding="utf-8") as handle:
        handle.write(line)


def safe_name(text):
    return re.sub(r"[^A-Za-z0-9_.-]", "_", str(text))


def validate_file_name(name):
    if not name or name in (".", "..") or len(name) > MAX_FILE_NAME_LENGTH:
        raise OperationError("Invalid file name.")
    if any(ch in name for ch in '/\\:*?"<>|') or any(ord(ch) < 32 for ch in name):
        raise OperationError("Invalid file name.")
    return name


class FileLock:
    """Lock implemented with exclusive lock files in temp/.

    Locks older than their timeout are treated as stale and removed,
    so a crashed process cannot hold a resource forever.
    """

    def __init__(self, resource, timeout=30, wait=0.0, busy_message=None):
        self.path = os.path.join(TEMP_DIR, f"{safe_name(resource)}.lock")
        self.timeout = float(timeout)
        self.wait = float(wait)
        self.busy_message = busy_message or BUSY_MESSAGE
        self.held = False

    def _is_stale(self):
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                info = json.load(handle)
            acquired_at = float(info["acquired_at"])
            timeout = float(info.get("timeout", self.timeout))
        except (OSError, ValueError, TypeError, KeyError):
            try:
                acquired_at = os.path.getmtime(self.path)
            except OSError:
                return True
            timeout = self.timeout
        return time.time() - acquired_at > timeout

    def _remove(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def acquire(self):
        os.makedirs(TEMP_DIR, exist_ok=True)
        deadline = time.time() + self.wait
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale():
                    self._remove()
                    continue
                if time.time() >= deadline:
                    return False
                time.sleep(0.05)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({
                    "owner_pid": os.getpid(),
                    "acquired_at": time.time(),
                    "timeout": self.timeout,
                }, handle)
            self.held = True
            return True

    def release(self):
        if self.held:
            self._remove()
            self.held = False

    def __enter__(self):
        if not self.acquire():
            raise LockBusyError(self.busy_message)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
