"""Shared constants, paths and small helper functions."""

import copy
import hashlib
import json
import os
import re
import time

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)
CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")
LOG_FILE = os.path.join(LOGS_DIR, "operations.log")

SERVER_NAMES = ("server1", "server2")
PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
DEFAULT_PERMISSION = "private"
MAX_CLIENTS = 3
CACHE_SIZE = 5
OPERATION_TIMEOUT = 30
REPLICA_COUNT = 2
MAX_FILE_SIZE = 500 * 1024
BUSY_MESSAGE = "File is being written by another process. Please retry later."
PERMISSION_DENIED_MESSAGE = "Permission denied."

_INVALID_NAME_RE = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


class FSError(Exception):
    """Error raised for any user-visible failure."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


def validate_file_name(file_name):
    if (not file_name or file_name in (".", "..") or file_name.startswith(".")
            or len(file_name) > 128 or _INVALID_NAME_RE.search(file_name)):
        raise FSError("Invalid file name.")
    return file_name


def ensure_base_dirs():
    dirs = [CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR]
    dirs += [os.path.join(SERVERS_DIR, name) for name in SERVER_NAMES]
    for directory in dirs:
        os.makedirs(directory, exist_ok=True)


def read_json(path, default):
    if not os.path.exists(path):
        return copy.deepcopy(default)
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = "{}.{}.{}.tmp".format(path, os.getpid(), time.time_ns())
    with open(tmp_path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, sort_keys=True)
    os.replace(tmp_path, path)


def now_str():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def file_id(owner, file_name):
    return "{}_{}".format(owner, file_name)


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()
