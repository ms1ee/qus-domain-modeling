"""Data import/export and backup/recovery submenus for administrators."""

import os

from config.settings import FILE_PATHS
from services.backup_service import backup_service
from services.data_service import data_service
from ui.console import Menu, MenuItem, ask, confirm, pause, print_heading


def _ask_path(prompt):
    return ask(prompt).strip().strip('"').strip("'")


def _export(kind, file_format):
    path = data_service.export_users(file_format) if kind == "users" \
        else data_service.export_books(file_format)
    if path:
        print(f"  Export successful: {path}")
    else:
        print("  Export failed. Check the export directory permissions and see logs/system.log.")
    pause()


def _import(kind):
    path = _ask_path("Path to a JSON or CSV file")
    if not path:
        return
    if kind == "users":
        success, message = data_service.import_users(path)
    else:
        success, message = data_service.import_books(path)
    print(f"  {message}" if success else f"  Import failed: {message}")
    pause()


def run_data_menu():
    menu = Menu("DATA IMPORT / EXPORT", [
        MenuItem("Export users (CSV)", lambda: _export("users", "csv")),
        MenuItem("Export users (JSON)", lambda: _export("users", "json")),
        MenuItem("Export books (JSON)", lambda: _export("books", "json")),
        MenuItem("Export books (CSV)", lambda: _export("books", "csv")),
        MenuItem("Import books (JSON or CSV)", lambda: _import("books")),
        MenuItem("Import users (JSON or CSV)", lambda: _import("users")),
    ])
    return menu.run()


def _backup_now():
    path = backup_service.create_backup()
    if path:
        print(f"  Backup created: {path}")
    else:
        print("  Backup failed. See logs/system.log for details.")
    pause()


def _list_backups():
    backups = backup_service.list_backups()
    print_heading(f"BACKUPS IN {FILE_PATHS['backup_dir']}")
    if not backups:
        print("  (no backups found)")
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {os.path.basename(path)}")
    pause()


def _restore():
    backups = backup_service.list_backups()
    if not backups:
        print("  No backups are available.")
        pause()
        return
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {os.path.basename(path)}")
    choice = ask("Enter the backup number or a full file path")
    if choice.isdigit() and 1 <= int(choice) <= len(backups):
        target = backups[int(choice) - 1]
    else:
        target = choice if os.path.isabs(choice) else os.path.join(FILE_PATHS["backup_dir"], choice)
    if not confirm("Restoring overwrites the current database. Continue?"):
        print("  Restore cancelled.")
        pause()
        return
    if backup_service.restore_backup(target):
        print("  Database restored successfully. A safety backup of the previous state was created.")
    else:
        print("  Restore failed: the file is missing, invalid, or could not be written. See logs.")
    pause()


def _auto_status():
    running = backup_service.is_auto_backup_running()
    print(f"  Automatic daily backup is {'running' if running else 'stopped'}.")
    print(f"  Interval: {backup_service.interval_seconds} seconds.")
    pause()


def run_backup_menu():
    menu = Menu("BACKUP & RECOVERY", [
        MenuItem("Create backup now", _backup_now),
        MenuItem("List backups", _list_backups),
        MenuItem("Restore from backup", _restore),
        MenuItem("Automatic backup status", _auto_status),
    ])
    return menu.run()
