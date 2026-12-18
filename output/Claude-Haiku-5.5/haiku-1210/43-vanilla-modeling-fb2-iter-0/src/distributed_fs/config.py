"""Configuration files stored in the config/ directory."""

import copy
import os

from distributed_fs.filelock import read_json, update_json, write_json
from distributed_fs.paths import (
    DEFAULT_SYSTEM_CONFIG,
    DEFAULT_USERS,
    PERMISSIONS_FILE,
    SYSTEM_CONFIG_FILE,
    USERS_FILE,
    ensure_base_dirs,
)


def ensure_default_config():
    """Create directories and default configuration files when missing."""
    ensure_base_dirs()
    if not os.path.isfile(USERS_FILE):
        write_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def load_users():
    """Return the user table: {username: {"password": ...}}."""
    return read_json(USERS_FILE, {})


def load_system_config():
    """Return system parameters merged over the built-in defaults."""
    merged = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    merged.update(read_json(SYSTEM_CONFIG_FILE, {}))
    return merged


def load_permissions():
    """Return the permission table: {file_id: permission_level}."""
    return read_json(PERMISSIONS_FILE, {})


def update_permissions(mutate):
    """Apply ``mutate`` to the permission table under a lock."""
    return update_json(PERMISSIONS_FILE, {}, mutate, lock_name="permissions_json")
