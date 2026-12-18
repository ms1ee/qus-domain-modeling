"""Data management menu: import/export, backup/restore and system log viewing."""
import os

from cli.console import Menu, MenuItem, ask, confirm, print_error, print_info, print_success, prompt
from cli.permissions import require_admin
from utils.backup import backup_manager
from utils.file_io import data_io
from utils.logger import read_recent_logs
from utils.validators import validator


class DataMenu:
    def __init__(self):
        self.menu = Menu("Data Import/Export, Backup & Logs", [
            MenuItem("1", "e", "Export users to CSV", self.export_users),
            MenuItem("2", "j", "Export books to JSON", self.export_books_json),
            MenuItem("3", "x", "Export books to CSV", self.export_books_csv),
            MenuItem("4", "i", "Import users (JSON/CSV)", self.import_users),
            MenuItem("5", "m", "Import books (JSON/CSV)", self.import_books),
            MenuItem("6", "k", "Create backup now", self.backup_now),
            MenuItem("7", "t", "Restore from backup", self.restore),
            MenuItem("8", "g", "View system log (last 30 lines)", self.view_log),
            MenuItem("0", "q", "Back to administrator menu", None),
        ])

    def run(self):
        if not require_admin():
            return
        self.menu.run()

    @staticmethod
    def _report(path):
        if path:
            print_success(f"Exported to {path}")
        else:
            print_error("Export failed. Check the error log and directory permissions.")

    def export_users(self):
        self._report(data_io.export_users_csv())
        return None

    def export_books_json(self):
        self._report(data_io.export_books_json())
        return None

    def export_books_csv(self):
        self._report(data_io.export_books_csv())
        return None

    def _import(self, function):
        path = ask("Path to the .json or .csv file", validator.validate_file_path)
        if path is None:
            return None
        if not os.path.isfile(path):
            print_error(f"File not found: {path}")
            return None
        if not confirm("Import records from this file?"):
            print_info("Import cancelled.")
            return None
        ok, message, _count = function(path)
        if ok:
            print_success(message)
        else:
            print_error(message)
        return None

    def import_users(self):
        return self._import(data_io.import_users)

    def import_books(self):
        return self._import(data_io.import_books)

    def backup_now(self):
        path = backup_manager.backup_database()
        if path:
            print_success(f"Backup created: {path}")
        else:
            print_error("Backup failed. Check the error log.")
        return None

    def restore(self):
        backups = backup_manager.list_backups()
        if not backups:
            print_info("No backup files found in data/backup.")
            return None
        for index, path in enumerate(backups, start=1):
            print(f"  [{index}] {os.path.basename(path)}")
        choice = prompt("Select a backup number (0 to cancel): ")
        if choice in ("", "0"):
            return None
        if not choice.isdigit() or not 1 <= int(choice) <= len(backups):
            print_error("Invalid selection.")
            return None
        if not confirm("Restoring overwrites the current database. Continue?"):
            print_info("Restore cancelled.")
            return None
        if backup_manager.restore_database(backups[int(choice) - 1]):
            print_success("Database restored successfully.")
        else:
            print_error("Restore failed. The backup may be invalid or unreadable.")
        return None

    def view_log(self):
        lines = read_recent_logs(30)
        if lines is None:
            print_error("Log file not found or unreadable.")
            return None
        for line in lines:
            print(line)
        return None
