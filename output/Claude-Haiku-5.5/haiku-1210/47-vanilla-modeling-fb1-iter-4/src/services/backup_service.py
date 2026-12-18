"""Database backup, restore and periodic automatic backup."""
import datetime
import os
import sqlite3
import threading

from config.settings import AUTO_BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_system_event

BACKUP_PREFIX = "library_backup_"
BACKUP_SUFFIX = ".db"


def _copy_database(source_path, destination_path):
    """Copy a SQLite database using the online backup API."""
    destination_dir = os.path.dirname(os.path.abspath(destination_path))
    os.makedirs(destination_dir, exist_ok=True)
    source = sqlite3.connect(source_path, timeout=10)
    try:
        destination = sqlite3.connect(destination_path, timeout=10)
        try:
            source.backup(destination)
        finally:
            destination.close()
    finally:
        source.close()


class BackupService:
    """Creates, lists and restores database backups; runs periodic backups."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    def backup_database(self, reason="manual"):
        """Create a backup in data/backup. Returns (success, path or message)."""
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        target = os.path.join(FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}{stamp}{BACKUP_SUFFIX}")
        try:
            _copy_database(db_manager.db_path, target)
        except PermissionError:
            log_error("BACKUP", "permission denied")
            return False, "Backup failed: permission denied for the backup directory."
        except (OSError, sqlite3.Error) as exc:
            log_error("BACKUP", str(exc))
            return False, "Backup failed: the backup file could not be created."
        log_system_event("BACKUP", f"{reason} backup created: {target}")
        return True, target

    def list_backups(self):
        """Return the backup file paths found in data/backup (sorted by name)."""
        try:
            names = os.listdir(FILE_PATHS["backup_dir"])
        except OSError:
            return []
        return [
            os.path.join(FILE_PATHS["backup_dir"], name)
            for name in sorted(names)
            if name.startswith(BACKUP_PREFIX) and name.endswith(BACKUP_SUFFIX)
        ]

    def restore_database(self, backup_path):
        """Restore the live database from a backup file. Returns (success, message)."""
        backup_path = "" if backup_path is None else str(backup_path).strip()
        if not backup_path or not os.path.isfile(backup_path):
            return False, "Backup file not found."
        try:
            check = sqlite3.connect(backup_path, timeout=10)
            try:
                integrity = check.execute("PRAGMA integrity_check").fetchone()[0]
                has_user_table = check.execute(
                    "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='user'"
                ).fetchone()[0]
            finally:
                check.close()
        except sqlite3.Error:
            return False, "The selected file is not a valid SQLite backup."
        if integrity != "ok" or not has_user_table:
            return False, "The selected file is not a valid library backup."

        safety_ok, safety_path = self.backup_database(reason="pre-restore")
        try:
            _copy_database(backup_path, db_manager.db_path)
            db_manager.create_schema()
        except PermissionError:
            log_error("RESTORE", "permission denied")
            return False, "Restore failed: permission denied for the database file."
        except (OSError, sqlite3.Error) as exc:
            log_error("RESTORE", str(exc))
            return False, "Restore failed: the database could not be overwritten."
        log_system_event("RESTORE", f"database restored from {backup_path}")
        note = f" Safety copy saved to {safety_path}." if safety_ok else " A safety copy could not be created."
        return True, f"Database restored from {backup_path}.{note}"

    def start_auto_backup(self, interval_seconds=AUTO_BACKUP_INTERVAL_SECONDS):
        """Start a daemon thread that creates periodic backups."""
        if self._thread is not None and self._thread.is_alive():
            return self._thread
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._auto_backup_loop,
            args=(interval_seconds,),
            name="auto-backup",
            daemon=True,
        )
        self._thread.start()
        log_system_event("AUTO_BACKUP", f"scheduled every {interval_seconds} seconds")
        return self._thread

    def stop_auto_backup(self):
        self._stop_event.set()

    def _auto_backup_loop(self, interval_seconds):
        while not self._stop_event.wait(interval_seconds):
            try:
                self.backup_database(reason="automatic")
            except Exception as exc:  # keep the scheduler alive
                log_error("AUTO_BACKUP", repr(exc))


backup_service = BackupService()
