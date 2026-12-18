"""Filesystem layout and low-level file helpers shared by all modules."""

import json
import os
import shutil
import tempfile
from datetime import datetime

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)
BASE_DIR = SRC_DIR  # system directories live under src/

CONFIG_DIR = os.path.join(BASE_DIR, "config")
CLIENTS_DIR = os.path.join(BASE_DIR, "clients")
SERVERS_DIR = os.path.join(BASE_DIR, "servers")
LOGS_DIR = os.path.join(BASE_DIR, "logs")
TEMP_DIR = os.path.join(BASE_DIR, "temp")
LOCKS_DIR = os.path.join(TEMP_DIR, "locks")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
INDEX_FILE = os.path.join(SERVERS_DIR, "file_index.json")
LOG_FILE = os.path.join(LOGS_DIR, "operations.log")

SERVER_NAMES = ("server1", "server2")


def server_dir(server_name):
    """Return the absolute directory of a storage server."""
    return os.path.join(SERVERS_DIR, server_name)


def ensure_dirs():
    """Create every required system directory."""
    dirs = [CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR, LOCKS_DIR]
    dirs.extend(server_dir(name) for name in SERVER_NAMES)
    for directory in dirs:
        os.makedirs(directory, exist_ok=True)


def remove_tree_contents(directory):
    """Delete everything inside a directory but keep the directory itself."""
    if not os.path.isdir(directory):
        return
    for name in os.listdir(directory):
        path = os.path.join(directory, name)
        try:
            if os.path.isdir(path) and not os.path.islink(path):
                shutil.rmtree(path, ignore_errors=True)
            else:
                os.remove(path)
        except OSError:
            pass


def read_text(path):
    """Read a UTF-8 text file without newline translation."""
    with open(path, "r", encoding="utf-8", newline="") as handle:
        return handle.read()


def write_text_atomic(path, text):
    """Write a text file atomically (temporary file followed by replace)."""
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".tmp_")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        os.replace(tmp_path, path)
    except BaseException:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def read_json(path, default):
    """Read a JSON file, returning default when missing or malformed."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def write_json_atomic(path, data):
    """Serialize data as JSON and write it atomically."""
    write_text_atomic(path, json.dumps(data, indent=2, sort_keys=True))


def now_iso():
    """Return the current local time as an ISO-8601 string."""
    return datetime.now().isoformat(timespec="seconds")
