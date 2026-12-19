"""Database backup, restore and periodic automatic backup."""
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import AUTO_BACKUP_INTERVAL_HOURS, BACKUP_DIR
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event

BACKUP_PREFIX = "library_backup_"


class BackupService:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    def backup_database(self):
        """Copy the live database into data/backup. Returns the backup path or None."""
        try:
            os.makedirs(BACKUP_DIR, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            target = os.path.join(BACKUP_DIR, f"{BACKUP_PREFIX}{stamp}.db")
            counter = 1
            while os.path.exists(target):
                target = os.path.join(BACKUP_DIR, f"{BACKUP_PREFIX}{stamp}_{counter}.db")
                counter += 1
            with db_manager.write_lock:
                source = sqlite3.connect(db_manager.db_path, timeout=10)
                try:
                    destination = sqlite3.connect(target)
                    try:
                        source.backup(destination)
                    finally:
                        destination.close()
                finally:
                    source.close()
            log_operation("backup", "system", f"file={target}")
            return target
        except (OSError, sqlite3.Error) as exc:
            log_error("backup_database", str(exc))
            return None

    def restore_database(self, backup_path):
        """Restore the database from a backup file. A safety copy is made first."""
        if not backup_path or not os.path.isfile(backup_path):
            return False, "Backup file not found."
        safety = self.backup_database()
        try:
            with db_manager.write_lock:
                db_manager.close_all()
                source = sqlite3.connect(backup_path)
                try:
                    integrity = source.execute("PRAGMA integrity_check").fetchone()[0]
                    if integrity != "ok":
                        return False, "The backup file failed the integrity check."
                    destination = sqlite3.connect(db_manager.db_path)
                    try:
                        source.backup(destination)
                    finally:
                        destination.close()
                finally:
                    source.close()
            db_manager.create_tables()
        except (OSError, sqlite3.Error) as exc:
            log_error("restore_database", str(exc))
            return False, "Restore failed. The file may not be a valid library database."
        log_operation("restore", "admin", f"file={backup_path}")
        note = f" A safety copy was saved to {os.path.basename(safety)}." if safety else ""
        return True, f"Database restored from {os.path.basename(backup_path)}.{note}"

    def list_backups(self):
        if not os.path.isdir(BACKUP_DIR):
            return []
        names = [
            name for name in os.listdir(BACKUP_DIR)
            if name.startswith(BACKUP_PREFIX) and (name.endswith(".db") or name.endswith(".sql"))
        ]
        return sorted(names)

    def start_auto_backup(self, interval_hours=AUTO_BACKUP_INTERVAL_HOURS):
        """Start a daemon thread that backs up the database periodically."""
        if self._thread is not None and self._thread.is_alive():
            return self._thread
        interval_seconds = max(1.0, float(interval_hours) * 3600)

        def _loop():
            while not self._stop_event.wait(interval_seconds):
                self.backup_database()

        self._thread = threading.Thread(target=_loop, name="auto-backup", daemon=True)
        self._thread.start()
        log_system_event("auto_backup_started", f"interval_hours={interval_hours}")
        return self._thread

    def stop_auto_backup(self):
        self._stop_event.set()


backup_service = BackupService()
