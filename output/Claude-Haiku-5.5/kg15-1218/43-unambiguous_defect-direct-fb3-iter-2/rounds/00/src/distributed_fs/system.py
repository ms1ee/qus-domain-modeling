"""System management: initialization and cleanup of the data directories."""

import os
import shutil

from distributed_fs.config import (
    CLIENTS_DIR,
    FILE_META_FILE,
    LOGS_DIR,
    PERMISSIONS_FILE,
    SERVERS_DIR,
    ensure_layout,
)
from distributed_fs.jsonstore import write_json


def _clear_directory(path):
    if not os.path.isdir(path):
        return
    for name in os.listdir(path):
        full = os.path.join(path, name)
        try:
            if os.path.isdir(full) and not os.path.islink(full):
                shutil.rmtree(full)
            else:
                os.remove(full)
        except OSError:
            pass


def init_system():
    """Create the necessary directory structure and default configuration."""
    ensure_layout()


def cleanup_system():
    """Delete all user data. Configuration files in config/ (users, system) are preserved.

    The file index files (file metadata and permissions) describe the deleted data,
    so they are reset as well.
    """
    for path in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
        _clear_directory(path)
    write_json(FILE_META_FILE, {})
    write_json(PERMISSIONS_FILE, {})
    ensure_layout()
