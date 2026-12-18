"""Database backup, restore and periodic automatic backup."""
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_DIR, BACKUP_INTERVAL_HOURS, ensure_directories
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event


class BackupService:
    def backup_database(self):
        """Copy the live database to data/backup. Returns the backup path or None."""
        try:
            ensure_directories()
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            target = os.path.join(BACKUP_DIR, f"library_backup_{stamp}.db")
        except OSError as exc:
            log_error("backup", str(exc))
            return None
        src = dst = None
        try:
            src = sqlite3.connect(db_manager.db_path, timeout=10)
            dst = sqlite3.connect(target)
            src.backup(dst)
            log_operation("backup", "system", f"Backup created: {target}")
            return target
        except (sqlite3.Error, OSError) as exc:
            log_error("backup", str(exc))
            print(f"Error: backup failed: {exc}")
            return None
        finally:
            for conn in (dst, src):
                if conn is not None:
                    conn.close()

    def list_backups(self):
        try:
            names = os.listdir(BACKUP_DIR)
        except OSError:
            return []
        return sorted(os.path.join(BACKUP_DIR, n) for n in names
                      if n.startswith("library_backup_") and n.endswith(".db"))

    def restore_database(self, path):
        """Restore the database from a SQLite backup file. Returns (bool, message)."""
        if not path or not os.path.isfile(path):
            log_error("restore", f"backup file not found: {path}")
            return False, "Backup file not found."
        try:
            check = sqlite3.connect(path, timeout=10)
            try:
                check.execute("SELECT name FROM sqlite_master LIMIT 1").fetchall()
            finally:
                check.close()
        except sqlite3.Error as exc:
            log_error("restore", f"invalid backup file {path}: {exc}")
            return False, "The selected file is not a valid database backup."
        safety = self.backup_database()
        src = dst = None
        try:
            src = sqlite3.connect(path, timeout=10)
            dst = sqlite3.connect(db_manager.db_path, timeout=10)
            src.backup(dst)
        except (sqlite3.Error, OSError) as exc:
            log_error("restore", str(exc))
            return False, f"Restore failed: {exc}"
        finally:
            for conn in (dst, src):
                if conn is not None:
                    conn.close()
        db_manager.ensure_schema()
        log_operation("restore", "system", f"Database restored from {path}")
        note = f" A safety copy was saved to {safety}." if safety else ""
        return True, f"Database restored from {os.path.basename(path)}.{note}"


class AutoBackupScheduler:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    def start(self, interval_hours=BACKUP_INTERVAL_HOURS):
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        interval = max(0.01, float(interval_hours)) * 3600
        self._thread = threading.Thread(target=self._run, args=(interval,),
                                        daemon=True, name="auto-backup")
        self._thread.start()
        log_system_event("auto_backup", f"Automatic backup scheduled every {interval_hours} hour(s)")

    def _run(self, interval):
        while not self._stop_event.wait(interval):
            backup_service.backup_database()

    def stop(self):
        self._stop_event.set()


backup_service = BackupService()
auto_backup_scheduler = AutoBackupScheduler()
