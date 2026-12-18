"""Database backup, restore and periodic automatic backup."""

import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_system_event

SQLITE_HEADER = b"SQLite format 3\x00"
LIBRARY_TABLES = {"user", "book", "user_book"}


class BackupService:
    """Creates library_backup_*.db files in data/backup and restores from them."""

    def __init__(self):
        self.interval_seconds = BACKUP_INTERVAL_SECONDS
        self._stop_event = threading.Event()
        self._thread = None
        self._state_lock = threading.Lock()

    @staticmethod
    def _copy(src, dst):
        if not os.path.isfile(src):
            return False, f"Source database not found: {src}"
        source = destination = None
        try:
            source = sqlite3.connect(src, timeout=10)
            destination = sqlite3.connect(dst, timeout=10)
            source.backup(destination)
            return True, dst
        except (sqlite3.Error, OSError) as exc:
            log_error("backup", f"copy {src} -> {dst} failed: {exc}")
            return False, f"Database copy failed: {exc}"
        finally:
            for conn in (source, destination):
                if conn is not None:
                    conn.close()

    def backup_database(self):
        """Create a timestamped backup. Returns (success, message)."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
        except OSError as exc:
            return False, f"Cannot create backup directory: {exc}"
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        path = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
        ok, message = self._copy(db_manager.db_path, path)
        if not ok:
            return False, message
        log_system_event("BACKUP", f"backup created at {path}")
        return True, f"Backup saved to {path}"

    @staticmethod
    def _has_library_tables(path) -> bool:
        try:
            conn = sqlite3.connect(path, timeout=5)
            try:
                names = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            finally:
                conn.close()
        except sqlite3.Error:
            return False
        return LIBRARY_TABLES.issubset(names)

    def restore_database(self, backup_path):
        """Restore the database from a backup file. A safety backup is made first."""
        path = (backup_path or "").strip().strip('"')
        if not path or not os.path.isfile(path):
            return False, "Backup file not found."
        try:
            with open(path, "rb") as handle:
                header = handle.read(16)
        except PermissionError:
            return False, "Permission denied when reading the backup file."
        except OSError as exc:
            return False, f"Cannot read backup file: {exc}"
        if header != SQLITE_HEADER:
            return False, "The selected file is not a valid SQLite database backup."
        if not self._has_library_tables(path):
            return False, "The backup does not contain the library tables (user, book, user_book)."
        ok, message = self.backup_database()
        if not ok:
            return False, f"Restore aborted: could not create a safety backup first ({message})."
        ok, message = self._copy(path, db_manager.db_path)
        if not ok:
            return False, f"Restore failed: {message}"
        log_system_event("RESTORE", f"database restored from {path}")
        return True, f"Database restored from {path}. The previous data was saved as a safety backup."

    def list_backups(self):
        """Return backup file paths, newest first."""
        directory = FILE_PATHS["backup_dir"]
        try:
            names = [n for n in os.listdir(directory) if n.startswith("library_backup_") and n.endswith(".db")]
        except FileNotFoundError:
            return []
        except OSError as exc:
            log_error("backup", f"cannot list backups: {exc}")
            return []
        return [os.path.join(directory, n) for n in sorted(names, reverse=True)]

    def start_periodic_backup(self, interval_seconds=None):
        """Start the daily (or configured) automatic backup thread. Returns (started, message)."""
        with self._state_lock:
            if self._thread is not None and self._thread.is_alive():
                return False, "Periodic backup is already running."
            self.interval_seconds = max(60, int(interval_seconds or self.interval_seconds))
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._loop, name="periodic-backup", daemon=True)
            self._thread.start()
        return True, f"Periodic backup started (every {self.interval_seconds} seconds)."

    def is_periodic_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def _loop(self):
        while not self._stop_event.wait(self.interval_seconds):
            ok, message = self.backup_database()
            if not ok:
                log_error("periodic_backup", message)

    def stop_periodic_backup(self) -> None:
        self._stop_event.set()


backup_service = BackupService()
