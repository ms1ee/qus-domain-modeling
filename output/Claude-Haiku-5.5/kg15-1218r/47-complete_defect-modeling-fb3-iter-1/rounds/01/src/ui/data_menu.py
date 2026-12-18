"""Data import/export, backup and recovery menu (administrator)."""

import os

from services.backup_service import backup_service
from services.data_io_service import data_io_service
from ui.console import pause, print_header, prompt_confirm, prompt_text
from ui.menu import MenuItem, run_menu


def _clean_path(text):
    return text.strip().strip('"').strip("'")


def run_data_menu():
    items = [
        MenuItem("Export user data (CSV)", _export_users, "u", admin_only=True),
        MenuItem("Export book data (JSON)", _export_books, "j", admin_only=True),
        MenuItem("Import users (JSON or CSV)", _import_users, "i", admin_only=True),
        MenuItem("Import books (JSON or CSV)", _import_books, "m", admin_only=True),
        MenuItem("Create database backup now", _backup_now, "k", admin_only=True),
        MenuItem("List backup files", _list_backups, "l", admin_only=True),
        MenuItem("Restore database from a backup", _restore, "r", admin_only=True),
    ]
    run_menu("DATA EXPORT / IMPORT AND BACKUP", items, back_label="Back to previous menu")


def _export_users():
    path = data_io_service.export_users_csv()
    print(f"Users exported to: {path}" if path else "Export failed. See logs/system.log for details.")


def _export_books():
    path = data_io_service.export_books_json()
    print(f"Books exported to: {path}" if path else "Export failed. See logs/system.log for details.")


def _import_users():
    path = _clean_path(prompt_text("Path to a .json or .csv user file"))
    ok, message = data_io_service.import_users(path)
    print(message)


def _import_books():
    path = _clean_path(prompt_text("Path to a .json or .csv book file"))
    ok, message = data_io_service.import_books(path)
    print(message)


def _backup_now():
    path = backup_service.backup_database()
    print(f"Backup created: {path}" if path else "Backup failed. See logs/system.log for details.")


def _list_backups():
    backups = backup_service.list_backups()
    print_header(f"BACKUP FILES ({len(backups)})")
    for path in backups:
        print(f"  {os.path.basename(path)}")
    if not backups:
        print("  (no backups found)")
    pause()


def _restore():
    backups = backup_service.list_backups()
    if backups:
        print("Available backups:")
        for path in backups[-10:]:
            print(f"  {path}")
    path = _clean_path(prompt_text("Full path of the backup file to restore"))
    if not prompt_confirm("Restoring replaces all current data. Continue?"):
        print("Restore cancelled.")
        return
    ok, message = backup_service.restore_database(path)
    print(message)
