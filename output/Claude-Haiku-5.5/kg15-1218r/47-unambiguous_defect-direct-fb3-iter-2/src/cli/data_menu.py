"""Administrator menu for data import/export, backup and recovery."""
import os

from cli.menu_helpers import Menu, confirm, print_table, read_input, require_permission
from services.backup_service import backup_service
from services.data_io_service import data_io_service


def _export_users():
    path = data_io_service.export_users_csv()
    print(f"Users exported to: {path}" if path else "Export failed. See logs/system.log for details.")


def _export_books_json():
    path = data_io_service.export_books_json()
    print(f"Books exported to: {path}" if path else "Export failed. See logs/system.log for details.")


def _export_books_csv():
    path = data_io_service.export_books_csv()
    print(f"Books exported to: {path}" if path else "Export failed. See logs/system.log for details.")


def _import_users():
    raw = read_input("Path to a user file (JSON or CSV): ")
    if raw is None or not raw.strip():
        print("No file given.")
        return
    _ok, msg = data_io_service.import_users(raw.strip())
    print(msg)


def _import_books():
    raw = read_input("Path to a book file (JSON or CSV): ")
    if raw is None or not raw.strip():
        print("No file given.")
        return
    _ok, msg = data_io_service.import_books(raw.strip())
    print(msg)


def _backup_now():
    path = backup_service.backup_database()
    print(f"Backup created: {path}" if path else "Backup failed. See logs/system.log for details.")


def _list_backups():
    backups = backup_service.list_backups()
    if not backups:
        print("No backup files found in data/backup.")
        return
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {os.path.basename(path)}")
    periodic = "running" if backup_service.is_periodic_running() else "stopped"
    print(f"Periodic automatic backup is {periodic}.")


def _restore():
    backups = backup_service.list_backups()
    if backups:
        for index, path in enumerate(backups, start=1):
            print(f"  {index}. {os.path.basename(path)}")
    raw = read_input("Enter a backup number from the list or a full file path (blank to cancel): ")
    if raw is None or not raw.strip():
        print("Restore cancelled.")
        return
    choice = raw.strip()
    if choice.isdigit() and backups and 1 <= int(choice) <= len(backups):
        source = backups[int(choice) - 1]
    else:
        source = choice
    if not confirm("Restoring replaces the current database (a safety copy is made first). Continue?"):
        print("Restore cancelled.")
        return
    if backup_service.restore_database(source):
        print("Database restored successfully.")
    else:
        print("Restore failed. The backup file may be missing or invalid. See logs/system.log.")


def data_menu():
    if not require_permission("data_export"):
        return
    Menu("Data Export, Import and Backup", [
        ("Export users (CSV)", "u", _export_users),
        ("Export books (JSON)", "j", _export_books_json),
        ("Export books (CSV)", "c", _export_books_csv),
        ("Import users (JSON/CSV)", "i", _import_users),
        ("Import books (JSON/CSV)", "m", _import_books),
        ("Back up database now", "k", _backup_now),
        ("List backup files", "l", _list_backups),
        ("Restore from a backup", "r", _restore),
    ]).run()
