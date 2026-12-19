"""Data management menu: import/export of users and books, and backup/restore."""
from menus.base_menu import ask, confirm, pause, print_header, print_result, print_table, run_menu
from services.auth_service import auth_service
from services.data_io_service import data_io_service
from utils.backup import backup_manager
from utils.validators import validator


def _require_admin():
    if not auth_service.is_admin():
        print("  [X] Administrator privileges are required.")
        pause()
        return False
    return True


def export_users_action():
    if not _require_admin():
        return
    path = data_io_service.export_users_csv()
    if path:
        print_result(True, f"Users exported to CSV: {path}")
    else:
        print_result(False, "Export failed (file or permission error). See logs/system.log.")
    pause()


def export_books_action():
    if not _require_admin():
        return
    path = data_io_service.export_books_json()
    if path:
        print_result(True, f"Books exported to JSON: {path}")
    else:
        print_result(False, "Export failed (file or permission error). See logs/system.log.")
    pause()


def _ask_file():
    path = ask("Path to a .json or .csv file")
    if path is None:
        return None
    return path.strip('"').strip("'")


def import_books_action():
    if not _require_admin():
        return
    path = _ask_file()
    if path is None:
        return
    print_result(*data_io_service.import_books(path))
    pause()


def import_users_action():
    if not _require_admin():
        return
    path = _ask_file()
    if path is None:
        return
    print_result(*data_io_service.import_users(path))
    pause()


def backup_action():
    if not _require_admin():
        return
    path = backup_manager.create_backup()
    if path:
        print_result(True, f"Backup created: {path}")
    else:
        print_result(False, "Backup failed. See logs/system.log.")
    pause()


def list_backups_action():
    if not _require_admin():
        return
    backups = backup_manager.list_backups()
    print_header(f"BACKUP FILES ({len(backups)})")
    print_table([{"File": path} for path in backups], [("File", "Backup file")])
    pause()


def restore_action():
    if not _require_admin():
        return
    backups = backup_manager.list_backups()
    if not backups:
        print_result(False, "No backup files found in data/backup.")
        pause()
        return
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {path}")
    choice = ask("Backup number to restore",
                 lambda v: (v.isdigit() and 1 <= int(v) <= len(backups), f"Enter a number from 1 to {len(backups)}."))
    if choice is None:
        return
    target = backups[int(choice) - 1]
    if not confirm("Restoring overwrites the current database (a safety backup is made first). Continue?"):
        print("  Restore cancelled.")
        pause()
        return
    if backup_manager.restore_backup(target):
        print_result(True, f"Database restored from {target}.")
    else:
        print_result(False, "Restore failed. The backup may be invalid. See logs/system.log.")
    pause()


def run_data_menu():
    if not _require_admin():
        return
    run_menu(
        "DATA MANAGEMENT",
        [
            ("e", "Export users (CSV)", export_users_action),
            ("x", "Export books (JSON)", export_books_action),
            ("i", "Import books (JSON/CSV)", import_books_action),
            ("m", "Import users (JSON/CSV)", import_users_action),
            ("k", "Create backup now", backup_action),
            ("l", "List backup files", list_backups_action),
            ("r", "Restore from backup", restore_action),
        ],
        back_label="Back to admin menu",
    )
