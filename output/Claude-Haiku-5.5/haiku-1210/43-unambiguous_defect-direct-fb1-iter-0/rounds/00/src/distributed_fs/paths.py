"""Path constants and directory layout of the distributed file system.

All system directories (config/, clients/, servers/, logs/, temp/) live under
src/, regardless of the current working directory.
"""
import os
import re

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")

SERVER_NAMES = ("server1", "server2")

_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.\-]{0,63}")


def is_valid_name(name):
    """Return True if name is safe to use as a user name or file name."""
    if not isinstance(name, str):
        return False
    if ".." in name:
        return False
    return _NAME_RE.fullmatch(name) is not None


def ensure_layout():
    """Create the required directory structure if it does not exist."""
    dirs = [CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR]
    dirs += [os.path.join(SERVERS_DIR, name) for name in SERVER_NAMES]
    for directory in dirs:
        os.makedirs(directory, exist_ok=True)
