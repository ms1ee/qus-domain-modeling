"""Data import/export, backup and restore (administrator)."""
import os

from cli.helpers import (
    confirm,
    print_error,
    print_info,
    print_table,
    read_input,
    read_int,
    report,
    require_admin,
    run_menu,
)
from config.settings import FILE_PATHS
from services.backup_service import backup_service
from services.data_service import data_service


def _ask_path(prompt, default=None):
    suffix = f" [{default}]" if default else ""
    text = read_input(f"{prompt}{suffix}: ")
    return text or default or ""


def export_users():
    require_admin()
    default = os.path.join(FILE_PATHS["export_dir"], "users_export.csv")
    path = _ask_path("Output CSV file", default)
    success, message = data_service.export_users_csv(path)
    report(success, message)


def export_books():
    require_admin()
    default = os.path.join(FILE_PATHS["export_dir"], "books_export.json")
    path = _ask_path("Output JSON file", default)
    success, message = data_service.export_books_json(path)
    report(success, message)


def import_users():
    require_admin()
    path = _ask_path("Path to users file (.json or .csv)")
    if not path or not os.path.isfile(path):
        print_error("File not found. Please check the path.")
        return
    success, message = data_service.import_users(path)
    report(success, message)


def import_books():
    require_admin()
    path = _ask_path("Path to books file (.json or .csv)")
    if not path or not os.path.isfile(path):
        print_error("File not found. Please check the path.")
        return
    success, message = data_service.import_books(path)
    report(success, message)


def backup_now():
    require_admin()
    path = backup_service.backup_database()
    if path:
        print(f"[OK] Backup created: {path}")
    else:
        print_error("Backup failed. See logs/system.log for details.")


def list_backups():
    require_admin()
    backups = backup_service.list_backups()
    print_table([{"No": i, "File": os.path.basename(p), "Path": p}
                 for i, p in enumerate(backups, start=1)],
                [("No", "No."), ("File", "File"), ("Path", "Path")])


def restore_backup():
    require_admin()
    backups = backup_service.list_backups()
    if not backups:
        print_info("No backup files found in data/backup.")
        return
    list_backups()
    index = read_int(f"Select backup number (1-{len(backups)}): ", 1, len(backups))
    if not confirm("Restoring will overwrite the current database. Continue?"):
        print_info("Restore cancelled.")
        return
    if backup_service.restore_database(backups[index - 1]):
        print("[OK] Database restored successfully.")
    else:
        print_error("Restore failed. The backup file may be invalid or inaccessible.")


def run():
    run_menu(
        "Data Import/Export & Backup",
        [
            ("e", "Export users to CSV", export_users),
            ("o", "Export books to JSON", export_books),
            ("i", "Import users from JSON/CSV", import_users),
            ("m", "Import books from JSON/CSV", import_books),
            ("p", "Create backup now", backup_now),
            ("l", "List backups", list_backups),
            ("r", "Restore from backup", restore_backup),
        ],
    )
