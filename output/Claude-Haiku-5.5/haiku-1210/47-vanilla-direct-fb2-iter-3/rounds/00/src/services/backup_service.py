"""Backup, restore and periodic automatic backup management."""

import os
import threading

from config.settings import AUTO_BACKUP_INTERVAL_HOURS, FILE_PATHS
from utils.database import db_manager, init_database
from utils.logger import log_error, log_system_event


class BackupService:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self.last_backup_path = None

    def create_backup(self):
        path = db_manager.backup_database()
        if path:
            self.last_backup_path = path
        return path

    def list_backups(self):
        folder = FILE_PATHS["backup_dir"]
        try:
            names = [name for name in os.listdir(folder)
                     if name.startswith("library_backup_") and name.endswith(".db")]
        except OSError:
            return []
        return [os.path.join(folder, name) for name in sorted(names, reverse=True)]

    def restore_backup(self, backup_path=None):
        path = backup_path
        if not path:
            backups = self.list_backups()
            path = backups[0] if backups else None
        if not path:
            return False, "No backup file is available to restore."
        if not os.path.isfile(path):
            return False, "Backup file not found."
        if db_manager.restore_database(path):
            init_database()
            return True, f"Database restored from {path}."
        return False, "Restore failed: the file is not a valid database backup."

    def is_auto_backup_running(self):
        return self._thread is not None and self._thread.is_alive()

    def start_auto_backup(self, interval_hours=None):
        if self.is_auto_backup_running():
            return False
        hours = interval_hours or AUTO_BACKUP_INTERVAL_HOURS
        seconds = max(60.0, float(hours) * 3600.0)
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, args=(seconds,),
                                        name="auto-backup", daemon=True)
        self._thread.start()
        log_system_event("auto_backup_started", f"interval {hours} hour(s)")
        return True

    def _run(self, seconds):
        while not self._stop_event.wait(seconds):
            try:
                self.create_backup()
            except Exception as exc:  # keep the scheduler alive
                log_error("auto_backup", str(exc))

    def stop_auto_backup(self):
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
        self._thread = None
        log_system_event("auto_backup_stopped", "automatic backup stopped")


backup_service = BackupService()
