"""Data backup, recovery and periodic automatic backup scheduling."""
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS, ensure_directories
from utils.database import db_manager
from utils.logger import log_error, log_system_event

BACKUP_PREFIX = "library_backup_"


def _close_quietly(conn):
    if conn is not None:
        try:
            conn.close()
        except sqlite3.Error:
            pass


def backup_database(reason="manual"):
    """Create a consistent copy of the database in data/backup. Returns the path or None."""
    ensure_directories()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    target = os.path.join(FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}{stamp}.db")
    source = None
    dest = None
    try:
        with db_manager.write_lock:
            source = sqlite3.connect(db_manager.db_path, timeout=10)
            dest = sqlite3.connect(target)
            source.backup(dest)
        log_system_event("BACKUP", f"{reason} backup saved to {target}")
        return target
    except (sqlite3.Error, OSError) as exc:
        log_error("backup_database", str(exc))
        return None
    finally:
        _close_quietly(source)
        _close_quietly(dest)


def list_backups():
    """Return the full paths of all backup files, sorted by name."""
    try:
        names = os.listdir(FILE_PATHS["backup_dir"])
    except OSError as exc:
        log_error("list_backups", str(exc))
        return []
    return sorted(
        os.path.join(FILE_PATHS["backup_dir"], name)
        for name in names
        if name.startswith(BACKUP_PREFIX) and name.endswith(".db")
    )


def _is_valid_database(path):
    conn = None
    try:
        conn = sqlite3.connect(path)
        row = conn.execute("PRAGMA integrity_check").fetchone()
        return row is not None and row[0] == "ok"
    except sqlite3.Error as exc:
        log_error("restore_database", f"invalid backup file {path}: {exc}")
        return False
    finally:
        _close_quietly(conn)


def restore_database(backup_path):
    """Restore the database from a backup file. A safety backup is taken first. Returns bool."""
    if not backup_path or not os.path.isfile(backup_path):
        log_error("restore_database", f"backup file not found: {backup_path}")
        return False
    if not _is_valid_database(backup_path):
        return False
    if backup_database(reason="pre-restore") is None:
        log_error("restore_database", "pre-restore backup failed; restore aborted")
        return False

    source = None
    dest = None
    try:
        with db_manager.write_lock:
            source = sqlite3.connect(backup_path, timeout=10)
            dest = sqlite3.connect(db_manager.db_path, timeout=10)
            source.backup(dest)
        db_manager.reset_pool()
        db_manager.create_tables()
        log_system_event("RESTORE", f"database restored from {backup_path}")
        return True
    except (sqlite3.Error, OSError) as exc:
        log_error("restore_database", str(exc))
        return False
    finally:
        _close_quietly(source)
        _close_quietly(dest)


class PeriodicBackupScheduler:
    """Runs backup_database() at a fixed interval on a daemon thread."""

    MIN_INTERVAL = 60

    def __init__(self, interval_seconds):
        self.interval_seconds = max(self.MIN_INTERVAL, int(interval_seconds))
        self._stop_event = threading.Event()
        self._thread = None

    def is_running(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self):
        if self.is_running():
            return False
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, name="periodic-backup", daemon=True)
        self._thread.start()
        log_system_event("BACKUP_SCHEDULER", f"started, interval={self.interval_seconds}s")
        return True

    def _loop(self):
        while not self._stop_event.wait(self.interval_seconds):
            backup_database(reason="periodic")

    def stop(self):
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None
        log_system_event("BACKUP_SCHEDULER", "stopped")


periodic_backup_scheduler = PeriodicBackupScheduler(BACKUP_INTERVAL_SECONDS)


def start_periodic_backup(interval_seconds=None):
    """Start the periodic automatic backup thread."""
    if interval_seconds is not None:
        periodic_backup_scheduler.interval_seconds = max(
            PeriodicBackupScheduler.MIN_INTERVAL, int(interval_seconds)
        )
    return periodic_backup_scheduler.start()


def stop_periodic_backup():
    """Stop the periodic automatic backup thread."""
    periodic_backup_scheduler.stop()
