"""Data import/export, backup and recovery menu (administrators only)."""
import os

from cli.console import Menu, confirm, pause, print_header, print_table, read, require_admin
from config.settings import FILE_PATHS
from services.backup_service import backup_service
from services.data_io_service import data_io_service

DATA_HELP = """
  Import accepts .json or .csv files (see Help > Input format instructions).
  Exports are written to data/export unless you specify another path.
  Backups are written to data/backup as library_backup_*.db.
  Restoring replaces all current data (a safety backup is created first).
"""


def _ask_output_path():
    value = read("Output file path (Enter for the default location): ")
    return value or None


class DataMenu:
    def __init__(self):
        self.menu = Menu("Data Export / Import / Backup", [
            ("Export user data (CSV)", self.export_users, "U"),
            ("Export book data (JSON)", self.export_books, "B"),
            ("Import data file (JSON/CSV)", self.import_data, "I"),
            ("Create database backup", self.create_backup, "C"),
            ("Restore database from backup", self.restore_backup, "R"),
            ("List backup files", self.list_backups, "L"),
            ("Start periodic automatic backup", self.start_auto_backup, "A"),
            ("View system log (last 20 lines)", self.view_log, "V"),
        ], help_text=DATA_HELP)

    def run(self):
        if not require_admin():
            return
        self.menu.run()

    def export_users(self):
        print_header("Export User Data (CSV)")
        path = data_io_service.export_users_csv(_ask_output_path())
        print(f"  Users exported to: {path}" if path else "  Export failed. Check the path and permissions.")
        pause()

    def export_books(self):
        print_header("Export Book Data (JSON)")
        path = data_io_service.export_books_json(_ask_output_path())
        print(f"  Books exported to: {path}" if path else "  Export failed. Check the path and permissions.")
        pause()

    def import_data(self):
        print_header("Import Data File")
        path = read("Path to the JSON or CSV file: ")
        if not path:
            print("  No file specified.")
            pause()
            return
        ok, message = data_io_service.import_file(path)
        print(f"  {message}")
        pause()

    def create_backup(self):
        print_header("Create Backup")
        path = backup_service.create_backup()
        print(f"  Backup created: {path}" if path else "  Backup failed. See logs/system.log for details.")
        pause()

    def restore_backup(self):
        print_header("Restore Database")
        backups = backup_service.list_backups()
        if backups:
            for index, path in enumerate(backups, start=1):
                print(f"  {index}. {os.path.basename(path)}")
        else:
            print("  No backup files found in data/backup.")
        path = read("Backup file path to restore (Enter to cancel): ")
        if not path:
            print("  Restore cancelled.")
            pause()
            return
        if not confirm("Restoring replaces ALL current data. Continue?"):
            print("  Restore cancelled.")
            pause()
            return
        ok = backup_service.restore_backup(path)
        print("  Database restored successfully." if ok else "  Restore failed: invalid or unreadable backup file.")
        pause()

    def list_backups(self):
        print_header("Backup Files")
        rows = [{"Name": os.path.basename(p), "Path": p} for p in backup_service.list_backups()]
        print_table(rows, [("Name", "File name"), ("Path", "Full path")])
        pause()

    def start_auto_backup(self):
        print_header("Automatic Backup")
        if backup_service.start_periodic_backup():
            print("  Periodic automatic backup started (daily).")
        else:
            print("  Periodic automatic backup is already running.")
        pause()

    def view_log(self):
        print_header("System Log (last 20 lines)")
        try:
            with open(FILE_PATHS["log_file"], "r", encoding="utf-8") as handle:
                lines = handle.readlines()
            for line in lines[-20:]:
                print("  " + line.rstrip())
            if not lines:
                print("  The log file is empty.")
        except FileNotFoundError:
            print("  Log file not found.")
        except PermissionError:
            print("  Permission denied while reading the log file.")
        except OSError as exc:
            print(f"  Unable to read the log file: {exc}")
        pause()
