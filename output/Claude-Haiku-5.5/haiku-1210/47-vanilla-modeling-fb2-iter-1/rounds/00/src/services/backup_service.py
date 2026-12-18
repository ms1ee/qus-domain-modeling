"""Data backup, recovery, and periodic automatic backups (SQLite backup API)."""

import sqlite3
import threading
from datetime import datetime
from pathlib import Path

from config import settings
from utils.database import db_manager
from utils.logger import log_error, log_system_event


class BackupService:
    """Creates library_backup_*.db snapshots in data/backup and restores them."""

    def __init__(self, db=None):
        self.db = db or db_manager
        self._stop_event = threading.Event()
        self._thread = None

    def backup_database(self):
        """Create a snapshot of the database. Returns the backup path or None."""
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        destination = Path(settings.BACKUP_DIR) / f"library_backup_{stamp}.db"
        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            with self.db.write_lock:
                source = sqlite3.connect(self.db.db_path, timeout=settings.DB_TIMEOUT_SECONDS)
                target = sqlite3.connect(str(destination))
                try:
                    source.backup(target)
                finally:
                    target.close()
                    source.close()
        except (sqlite3.Error, OSError) as exc:
            log_error("backup", str(exc))
            return None
        log_system_event("backup", f"database backed up to {destination}")
        return str(destination)

    def restore_database(self, backup_path) -> bool:
        """Replace the current database with the given backup file."""
        source_path = Path(backup_path)
        if not source_path.is_file():
            log_error("restore", f"backup file not found: {backup_path}")
            return False
        try:
            probe = sqlite3.connect(str(source_path))
            try:
                probe.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()
            finally:
                probe.close()
        except sqlite3.Error as exc:
            log_error("restore", f"invalid backup file: {exc}")
            return False
        if self.backup_database() is None:
            log_error("restore", "safety backup failed; restore aborted")
            return False
        try:
            with self.db.write_lock:
                source = sqlite3.connect(str(source_path))
                target = sqlite3.connect(self.db.db_path)
                try:
                    source.backup(target)
                finally:
                    target.close()
                    source.close()
        except (sqlite3.Error, OSError) as exc:
            log_error("restore", str(exc))
            return False
        self.db.initialize_schema()
        log_system_event("restore", f"database restored from {source_path}")
        return True

    def list_backups(self) -> list:
        """Return backup file paths, newest first."""
        try:
            files = sorted(Path(settings.BACKUP_DIR).glob("library_backup_*.db"), reverse=True)
        except OSError as exc:
            log_error("list backups", str(exc))
            return []
        return [str(path) for path in files]

    def start_periodic_backup(self, interval_hours=None) -> bool:
        """Start a daemon thread that backs up the database periodically."""
        if self._thread is not None and self._thread.is_alive():
            return True
        hours = interval_hours or settings.BACKUP_INTERVAL_HOURS
        interval_seconds = max(1, int(hours)) * 3600
        self._stop_event.clear()

        def _loop():
            while not self._stop_event.wait(interval_seconds):
                self.backup_database()

        self._thread = threading.Thread(target=_loop, name="periodic-backup", daemon=True)
        self._thread.start()
        log_system_event("backup scheduler", f"periodic backup every {hours} hour(s)")
        return True

    def stop_periodic_backup(self) -> None:
        self._stop_event.set()


backup_service = BackupService()
