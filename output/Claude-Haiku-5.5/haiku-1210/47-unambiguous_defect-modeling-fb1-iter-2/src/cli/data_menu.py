"""Administrator data tools: import/export, backup and restore, chart cleanup."""
from cli.console import ask, confirm, pause, print_header
from cli.menu import Menu, MenuItem
from utils.backup_manager import backup_manager
from utils.file_handler import file_handler
from utils.validators import validator


def _optional_path(prompt: str):
    return ask(prompt, validator.validate_path, optional=True)


class DataMenu:
    def __init__(self) -> None:
        self.menu = Menu(
            "DATA IMPORT / EXPORT AND BACKUP",
            [
                MenuItem("1", "Export users (CSV, default)", self._export_users, "u"),
                MenuItem("2", "Export books (JSON, default)", self._export_books, "b"),
                MenuItem("3", "Import users (JSON or CSV)", self._import_users, "i"),
                MenuItem("4", "Import books (JSON or CSV)", self._import_books, "m"),
                MenuItem("5", "Create database backup now", self._backup, "k"),
                MenuItem("6", "Restore database from backup", self._restore, "r"),
                MenuItem("7", "Clean up old chart files", self._clean_charts, "c"),
            ],
            help_topic="data",
            admin_only=True,
        )

    def run(self) -> None:
        self.menu.run()

    def _export_users(self) -> None:
        print_header("EXPORT USERS")
        path = _optional_path("Output file (.csv or .json; Enter for data/export)")
        if path is None:
            return
        ok = file_handler.export_users(path or None)
        print("SUCCESS: user data exported." if ok else "FAILED: export could not be written (see logs).")
        pause()

    def _export_books(self) -> None:
        print_header("EXPORT BOOKS")
        path = _optional_path("Output file (.json or .csv; Enter for data/export)")
        if path is None:
            return
        ok = file_handler.export_books(path or None)
        print("SUCCESS: book data exported." if ok else "FAILED: export could not be written (see logs).")
        pause()

    def _import_file(self, title: str, action) -> None:
        print_header(title)
        path = ask("Path to the .json or .csv file", validator.validate_path)
        if path is None:
            return
        count = action(path)
        if count is None:
            print("FAILED: the file could not be read. Check the path and format (see logs).")
        else:
            print(f"SUCCESS: {count} record(s) imported. Duplicates and invalid rows were skipped.")
        pause()

    def _import_users(self) -> None:
        self._import_file("IMPORT USERS", file_handler.import_users)

    def _import_books(self) -> None:
        self._import_file("IMPORT BOOKS", file_handler.import_books)

    def _backup(self) -> None:
        print_header("DATABASE BACKUP")
        path = backup_manager.create_backup()
        print(f"SUCCESS: backup created at {path}" if path else "FAILED: backup could not be created.")
        pause()

    def _restore(self) -> None:
        print_header("DATABASE RESTORE")
        backups = backup_manager.list_backups()
        if backups:
            print("Available backups (newest first):")
            for index, path in enumerate(backups, start=1):
                print(f"  {index}. {path}")
        else:
            print("No backups found in data/backup.")
        path = ask("Backup file path to restore", validator.validate_path)
        if path is None:
            return
        if not confirm("Restoring overwrites the current data. A safety backup is created first."):
            print("Restore cancelled.")
            pause()
            return
        ok = backup_manager.restore_backup(path)
        print("SUCCESS: database restored." if ok else "FAILED: restore failed (file missing or invalid).")
        pause()

    def _clean_charts(self) -> None:
        print_header("CLEAN UP CHARTS")
        try:
            from utils.chart_generator import chart_generator
            removed = chart_generator.clean_old_charts()
            print(f"Removed {removed} outdated chart file(s).")
        except ImportError as exc:
            print(f"Charts are unavailable: {exc}")
        pause()
