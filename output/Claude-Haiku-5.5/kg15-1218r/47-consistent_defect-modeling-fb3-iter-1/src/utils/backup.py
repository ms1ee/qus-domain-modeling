"""Database backup, restore and periodic automatic backup."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event


class BackupManager:
    """Creates library_backup_*.db snapshots in data/backup and restores them."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    @property
    def backup_dir(self) -> str:
        return FILE_PATHS["backup_dir"]

    @staticmethod
    def _copy_database(source: str, target: str) -> None:
        src = sqlite3.connect(source)
        dst = sqlite3.connect(target)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()

    def create_backup(self, verbose: bool = True) -> str | None:
        """Create a timestamped backup. Returns the backup path, or None on failure."""
        try:
            if not os.path.isfile(db_manager.db_path):
                raise FileNotFoundError(f"Database file not found: {db_manager.db_path}")
            os.makedirs(self.backup_dir, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            target = os.path.join(self.backup_dir, f"library_backup_{stamp}.db")
            self._copy_database(db_manager.db_path, target)
            log_operation("backup", "system", f"Backup created: {target}")
            if verbose:
                print(f"[OK] Backup created: {target}")
            return target
        except (sqlite3.Error, OSError) as exc:
            log_error("backup", str(exc))
            if verbose:
                print(f"[ERROR] Backup failed: {exc}")
            return None

    def list_backups(self) -> list:
        """Return backup file paths, newest first."""
        pattern = os.path.join(self.backup_dir, "library_backup_*.db")
        try:
            return sorted(glob.glob(pattern), reverse=True)
        except OSError as exc:
            log_error("list_backups", str(exc))
            return []

    def restore_backup(self, backup_path: str) -> tuple:
        """Restore the database from backup_path. The current database is saved first."""
        if not backup_path or not os.path.isfile(backup_path):
            return False, f"Backup file not found: {backup_path}"
        try:
            check = sqlite3.connect(backup_path)
            try:
                check.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()
            finally:
                check.close()
        except sqlite3.Error:
            return False, "The selected file is not a valid SQLite backup."
        safety = self.create_backup(verbose=False)
        try:
            self._copy_database(backup_path, db_manager.db_path)
        except (sqlite3.Error, OSError) as exc:
            log_error("restore", str(exc))
            return False, f"Restore failed: {exc}"
        log_operation("restore", "system", f"Restored database from {backup_path}")
        note = f" Previous state saved to {safety}." if safety else " (Warning: could not save the previous state.)"
        return True, f"Database restored from {os.path.basename(backup_path)}.{note}"

    def start_periodic_backup(self, interval_hours: float = BACKUP_INTERVAL_HOURS) -> None:
        """Start a daemon thread that creates a backup every interval_hours."""
        if self._thread is not None and self._thread.is_alive():
            return
        interval = interval_hours * 3600

        def _loop():
            while not self._stop_event.wait(interval):
                result = self.create_backup(verbose=False)
                log_system_event("periodic_backup", f"result={result}")

        self._thread = threading.Thread(target=_loop, name="periodic-backup", daemon=True)
        self._thread.start()

    def stop_periodic_backup(self) -> None:
        self._stop_event.set()


backup_manager = BackupManager()
