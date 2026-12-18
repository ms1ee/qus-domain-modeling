"""Data import/export and backup/restore menu (administrators)."""
from cli.menu import (
    Menu,
    MenuItem,
    ask_text,
    confirm,
    pause,
    print_error,
    print_header,
    print_info,
    print_success,
    require_admin,
)
from services.backup_service import backup_service
from services.data_io_service import data_io_service


def _export_result(path, label):
    if path:
        print_success(f"{label} exported to: {path}")
    else:
        print_error(f"{label} export failed. Check the folder permissions and the log file.")
    pause()
    return None


def export_users_flow():
    if not require_admin():
        return None
    return _export_result(data_io_service.export_users_csv(), "User data (CSV)")


def export_books_flow():
    if not require_admin():
        return None
    return _export_result(data_io_service.export_books_json(), "Book data (JSON)")


def _ask_import_path():
    print_info("Supported formats: JSON (.json) and CSV (.csv). Example: evaluation/test_users.json")
    return ask_text("File path")


def import_books_flow():
    if not require_admin():
        return None
    path = _ask_import_path()
    if path is None:
        return None
    ok, msg = data_io_service.import_books(path)
    print_success(msg) if ok else print_error(msg)
    pause()
    return None


def import_users_flow():
    if not require_admin():
        return None
    path = _ask_import_path()
    if path is None:
        return None
    ok, msg = data_io_service.import_users(path)
    print_success(msg) if ok else print_error(msg)
    pause()
    return None


def backup_now_flow():
    if not require_admin():
        return None
    path = backup_service.create_backup()
    if path:
        print_success(f"Backup created: {path}")
    else:
        print_error("Backup failed. Check the log file for details.")
    pause()
    return None


def list_backups_flow():
    if not require_admin():
        return None
    backups = backup_service.list_backups()
    print_header("AVAILABLE BACKUPS")
    if not backups:
        print_info("No backups found in the backup folder.")
    for index, path in enumerate(backups, start=1):
        print(f"  [{index}] {path}")
    pause()
    return None


def restore_backup_flow():
    if not require_admin():
        return None
    backups = backup_service.list_backups()
    print_header("RESTORE FROM BACKUP")
    for index, path in enumerate(backups, start=1):
        print(f"  [{index}] {path}")
    selection = ask_text("Enter a backup number from the list, or a full path to a .db backup")
    if selection is None:
        return None
    path = selection
    if selection.isdigit() and 1 <= int(selection) <= len(backups):
        path = backups[int(selection) - 1]
    print_info("Restoring replaces the current database. A safety backup is made first.")
    if not confirm("Are you sure you want to restore this backup?"):
        print_info("Restore cancelled.")
        return None
    if backup_service.restore_backup(path):
        print_success("Database restored successfully.")
    else:
        print_error("Restore failed. The file may be missing, invalid or inaccessible.")
    pause()
    return None


def run_data_menu():
    if not require_admin():
        return None
    menu = Menu("DATA IMPORT / EXPORT AND BACKUP", [
        MenuItem("1", "e", "Export users (CSV)", export_users_flow),
        MenuItem("2", "x", "Export books (JSON)", export_books_flow),
        MenuItem("3", "i", "Import books (JSON or CSV)", import_books_flow),
        MenuItem("4", "m", "Import users (JSON or CSV)", import_users_flow),
        MenuItem("5", "k", "Create backup now", backup_now_flow),
        MenuItem("6", "l", "List backups", list_backups_flow),
        MenuItem("7", "r", "Restore from backup", restore_backup_flow),
    ])
    menu.run()
    return None
