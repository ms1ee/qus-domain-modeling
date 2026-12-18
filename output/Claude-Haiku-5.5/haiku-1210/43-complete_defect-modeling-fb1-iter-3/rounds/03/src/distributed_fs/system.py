"""System-level commands: init and cleanup."""
import os
import shutil

from distributed_fs.config import ensure_config_files
from distributed_fs.paths import CLIENTS_DIR, LOGS_DIR, SERVERS_DIR, ensure_directories


def init_system():
    ensure_directories()
    ensure_config_files()
    return "System initialized."


def cleanup_system():
    """Delete user data (contents of servers/, clients/, logs/); config/ is preserved."""
    for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
        _clear_directory(directory)
    ensure_directories()
    return "System cleaned up."


def _clear_directory(directory):
    if not os.path.isdir(directory):
        return
    for entry in os.listdir(directory):
        path = os.path.join(directory, entry)
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path, ignore_errors=True)
        else:
            try:
                os.remove(path)
            except OSError:
                pass
