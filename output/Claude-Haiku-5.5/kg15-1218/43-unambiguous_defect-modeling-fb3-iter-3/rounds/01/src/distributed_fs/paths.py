"""Absolute locations of all system directories (relative to src/)."""
import os
import re

from distributed_fs.errors import FSError

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")
LOCKS_DIR = os.path.join(TEMP_DIR, "locks")
QUEUE_DIR = os.path.join(TEMP_DIR, "queue")

LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")

DEFAULT_SERVER_IDS = ("server1", "server2")

_FILE_NAME_RE = re.compile(r"[A-Za-z0-9._-]{1,128}")
_USER_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,64}")


def ensure_layout():
    """Create every required directory (works from any working directory)."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR,
                      TEMP_DIR, LOCKS_DIR, QUEUE_DIR):
        os.makedirs(directory, exist_ok=True)
    for server_id in DEFAULT_SERVER_IDS:
        os.makedirs(os.path.join(SERVERS_DIR, server_id), exist_ok=True)


def validate_file_name(name):
    if (not name or not _FILE_NAME_RE.fullmatch(name) or name in (".", "..")
            or name.endswith((".sum", ".tmp"))):
        raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-' (max 128 chars).")
    return name


def validate_user_id(user_id):
    if not user_id or not _USER_ID_RE.fullmatch(user_id):
        raise FSError("Invalid user name.")
    return user_id
