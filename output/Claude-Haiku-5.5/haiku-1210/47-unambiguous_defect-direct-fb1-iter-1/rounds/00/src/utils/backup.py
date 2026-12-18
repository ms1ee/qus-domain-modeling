"""Database backup, restore and periodic automatic backups."""
import glob
import os
import sqlite3
import threading

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS
from utils.database import DB_ERRORS, db_manager
from utils.logger import log_error, log_operation, log_system_event
from utils.timeutil import file_timestamp


class BackupManager:
    def __init__(self):
        self._thread = None
        self._stop_event = threading.Event()

    def _copy_database(self, src_path, dst_path):
        with db_manager.write_lock:
            src = sqlite3.connect(src_path, timeout=10)
            dst = sqlite3.connect(dst_path)
            try:
                src.backup(dst)
            finally:
                dst.close()
                src.close()

    def create_backup(self):
        """Create library_backup_YYYYmmdd_HHMMSS.db in data/backup. Returns the path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            target = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{file_timestamp()}.db")
            self._copy_database(db_manager.db_path, target)
        except (OSError, sqlite3.Error) as exc:
            log_error("create_backup", str(exc))
            print(f"Backup failed: {exc}")
            return None
        log_operation("backup", "system", f"created {target}")
        return target

    def restore_backup(self, backup_path):
        """Restore the database from a backup file. A safety backup is taken first."""
        backup_path = (backup_path or "").strip()
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore_backup", f"file not found: {backup_path}")
            print("Restore failed: the backup file was not found.")
            return False
        try:
            # Verify that the file is a readable SQLite library database.
            check = sqlite3.connect(backup_path)
            try:
                found = check.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'user'"
                ).fetchone()
            finally:
                check.close()
            if not found:
                print("Restore failed: the file is not a valid library backup.")
                return False
            safety = self.create_backup()
            if safety:
                print(f"Safety backup created: {safety}")
            with db_manager.write_lock:
                src = sqlite3.connect(backup_path)
                dst = sqlite3.connect(db_manager.db_path)
                try:
                    src.backup(dst)
                finally:
                    dst.close()
                    src.close()
        except (OSError, sqlite3.Error) as exc:
            log_error("restore_backup", str(exc))
            print(f"Restore failed: {exc}")
            return False
        log_operation("restore", "system", f"restored from {backup_path}")
        return True

    def list_backups(self):
        """Return backup file paths (library_backup_*.db / *.sql), newest first."""
        directory = FILE_PATHS["backup_dir"]
        try:
            files = glob.glob(os.path.join(directory, "library_backup_*.db"))
            files += glob.glob(os.path.join(directory, "library_backup_*.sql"))
        except OSError as exc:
            log_error("list_backups", str(exc))
            return []
        return sorted(files, reverse=True)

    def _loop(self, interval_seconds):
        while not self._stop_event.wait(interval_seconds):
            path = self.create_backup()
            log_system_event("auto_backup", f"result={path}")

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        """Start a daemon thread that creates a backup every interval_hours."""
        if self._thread is not None and self._thread.is_alive():
            return True
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._loop,
            args=(interval_hours * 3600,),
            name="auto-backup",
            daemon=True,
        )
        self._thread.start()
        log_system_event("auto_backup", f"scheduled every {interval_hours} hour(s)")
        return True

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_manager = BackupManager()
