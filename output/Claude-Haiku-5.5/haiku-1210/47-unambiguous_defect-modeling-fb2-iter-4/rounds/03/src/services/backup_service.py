"""Data backup and recovery with periodic automatic backups."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import AUTO_BACKUP_INTERVAL_HOURS, FILE_PATHS
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation, log_system_event


class BackupService:
    def __init__(self):
        self.interval_hours = AUTO_BACKUP_INTERVAL_HOURS
        self._stop_event = threading.Event()
        self._thread = None

    def backup_database(self):
        """Copy the live database to data/backup. Returns the backup path or None."""
        source = db_manager.db_path
        if not os.path.isfile(source):
            log_error("BACKUP", f"database file not found: {source}")
            print("Backup failed: database file not found.")
            return None
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        dest = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
        src_conn = dst_conn = None
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            src_conn = sqlite3.connect(source)
            dst_conn = sqlite3.connect(dest)
            src_conn.backup(dst_conn)
        except (sqlite3.Error, OSError) as exc:
            log_error("BACKUP", str(exc))
            print(f"Backup failed: {exc}")
            return None
        finally:
            for conn in (src_conn, dst_conn):
                if conn is not None:
                    conn.close()
        log_operation("BACKUP", "system", f"created {dest}")
        return dest

    def list_backups(self):
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        return sorted(glob.glob(pattern))

    def restore_database(self, backup_path):
        """Restore the database from a backup file. Returns True on success."""
        path = "" if backup_path is None else str(backup_path).strip()
        if not path:
            print("No backup file specified.")
            return False
        try:
            if not os.path.isfile(path):
                print(f"Backup file not found: {path}")
                log_error("RESTORE", f"not found: {path}")
                return False
            check = sqlite3.connect(path)
            try:
                tables = {r[0] for r in check.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'")}
                integrity = check.execute("PRAGMA quick_check").fetchone()[0]
            finally:
                check.close()
            if integrity != "ok" or "user" not in tables or "book" not in tables:
                print("The selected file is not a valid library backup.")
                log_error("RESTORE", f"invalid backup: {path}")
                return False
            self.backup_database()  # safety snapshot of the current data
            db_manager.close_all()
            target = sqlite3.connect(db_manager.db_path)
            source = sqlite3.connect(path)
            try:
                source.backup(target)
            finally:
                source.close()
                target.close()
            init_database(quiet=True)
        except (sqlite3.Error, OSError) as exc:
            log_error("RESTORE", str(exc))
            print(f"Restore failed: {exc}")
            return False
        log_system_event("RESTORE", f"database restored from {path}")
        return True

    def start_periodic_backup(self, interval_hours=None):
        if self._thread is not None and self._thread.is_alive():
            return
        hours = interval_hours or self.interval_hours
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_periodic, args=(hours * 3600,),
            name="auto-backup", daemon=True)
        self._thread.start()
        log_system_event("AUTO_BACKUP", f"periodic backup every {hours} hour(s) started")

    def _run_periodic(self, interval_seconds):
        while not self._stop_event.wait(interval_seconds):
            self.backup_database()

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
