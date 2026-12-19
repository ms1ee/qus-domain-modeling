"""Database backup, recovery and periodic automatic backup."""
import datetime
import glob
import os
import sqlite3
import threading

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_system_event


class BackupManager:
    def __init__(self):
        self.backup_dir = FILE_PATHS["backup_dir"]
        self._stop_event = threading.Event()
        self._thread = None

    def create_backup(self):
        """Create a consistent snapshot in data/backup. Returns the file path or None."""
        src = dst = None
        try:
            os.makedirs(self.backup_dir, exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            path = os.path.join(self.backup_dir, f"library_backup_{stamp}.db")
            src = sqlite3.connect(db_manager.db_path)
            dst = sqlite3.connect(path)
            src.backup(dst)
            log_system_event("BACKUP", f"created {path}")
            return path
        except (sqlite3.Error, OSError) as exc:
            log_error("BACKUP", str(exc))
            return None
        finally:
            for conn in (dst, src):
                if conn is not None:
                    conn.close()

    def list_backups(self):
        return sorted(glob.glob(os.path.join(self.backup_dir, "library_backup_*.db")))

    def restore_backup(self, path):
        """Restore the database from a backup file. Returns True on success."""
        src = dst = None
        try:
            if not os.path.isfile(path):
                log_error("RESTORE", f"backup file not found: {path}")
                return False
            self.create_backup()  # safety snapshot of the current data
            db_manager.close_all()
            src = sqlite3.connect(path)
            dst = sqlite3.connect(db_manager.db_path)
            src.backup(dst)
            db_manager.create_tables()
            log_system_event("RESTORE", f"database restored from {path}")
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("RESTORE", str(exc))
            return False
        finally:
            for conn in (dst, src):
                if conn is not None:
                    conn.close()

    def start_periodic_backup(self, interval=BACKUP_INTERVAL_SECONDS):
        """Start a daemon thread that creates a backup every `interval` seconds."""
        if self._thread is not None and self._thread.is_alive():
            return False
        self._stop_event.clear()

        def loop():
            while not self._stop_event.wait(interval):
                self.create_backup()

        self._thread = threading.Thread(target=loop, name="periodic-backup", daemon=True)
        self._thread.start()
        log_system_event("BACKUP", f"periodic backup started (every {interval} seconds)")
        return True

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_manager = BackupManager()
