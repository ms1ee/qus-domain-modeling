"""Shared constants, JSON/text storage helpers, file locks and operation logging."""

import copy
import hashlib
import json
import os
import re
import time

from typing import Optional

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
INDEX_FILE = os.path.join(SERVERS_DIR, "file_index.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
PERMISSION_RULES = {
    "full": {"read", "write", "delete"},
    "writable": {"read", "write"},
    "readonly": {"read"},
    "private": set(),
}
FILE_NAME_PATTERN = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")
OPERATION_TIMEOUT = 30

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}


class FSError(Exception):
    """User-facing error raised by proxy and client operations."""


def timestamp_str() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def make_file_id(owner: str, file_name: str) -> str:
    return f"{owner}_{file_name}"


def sha256_text(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def ensure_environment() -> None:
    """Create the directory layout and default configuration if they are missing."""
    directories = (
        CONFIG_DIR,
        CLIENTS_DIR,
        SERVERS_DIR,
        LOGS_DIR,
        TEMP_DIR,
        os.path.join(SERVERS_DIR, "server1"),
        os.path.join(SERVERS_DIR, "server2"),
    )
    for directory in directories:
        os.makedirs(directory, exist_ok=True)
    if not os.path.exists(USERS_FILE):
        write_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.exists(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.exists(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})
    if not os.path.exists(INDEX_FILE):
        write_json(INDEX_FILE, {})


def read_json(path: str, default):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path: str, data) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
    os.replace(tmp_path, path)


def read_text(path: str) -> Optional[str]:
    try:
        with open(path, "r", encoding="utf-8", newline="") as fh:
            return fh.read()
    except (OSError, UnicodeDecodeError):
        return None


def write_text_atomic(path: str, content: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "w", encoding="utf-8", newline="") as fh:
        fh.write(content)
    os.replace(tmp_path, path)


class FileLock:
    """Lock implemented with an exclusively created lock file in temp/.

    Locks older than the timeout are considered abandoned and are removed.
    """

    def __init__(self, name, timeout=OPERATION_TIMEOUT, wait=0.0,
                 busy_message="Resource is busy, please retry later."):
        self.path = os.path.join(TEMP_DIR, f"{name}.lock")
        self.timeout = timeout
        self.wait = wait
        self.busy_message = busy_message
        self.held = False

    def acquire(self) -> bool:
        os.makedirs(TEMP_DIR, exist_ok=True)
        deadline = time.monotonic() + self.wait
        while True:
            if self._try_create():
                self.held = True
                return True
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.05)

    def _try_create(self) -> bool:
        for _ in range(3):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if not self._expire_if_stale():
                    return False
                continue
            with os.fdopen(fd, "w") as fh:
                fh.write(f"{os.getpid()} {time.time()}")
            return True
        return False

    def _expire_if_stale(self) -> bool:
        try:
            age = time.time() - os.path.getmtime(self.path)
        except FileNotFoundError:
            return True
        if age < self.timeout:
            return False
        try:
            os.remove(self.path)
            return True
        except FileNotFoundError:
            return True
        except OSError:
            return False

    def release(self) -> None:
        if self.held:
            self.held = False
            try:
                os.remove(self.path)
            except OSError:
                pass

    def __enter__(self):
        if not self.acquire():
            raise FSError(self.busy_message)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False


def log_operation(user_id, operation, target, permission, result) -> None:
    """Append one line to logs/operations.log."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    line = (
        f"{timestamp_str()} | user={user_id or '-'} | operation={operation} | "
        f"target={target or '-'} | permission={permission or '-'} | result={result}\n"
    )
    with open(LOG_FILE, "a", encoding="utf-8") as fh:
        fh.write(line)
