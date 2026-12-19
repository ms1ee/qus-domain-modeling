"""Data management menu: import/export of users and books, backups and recovery."""

import os

from cli.console import ask, choose, confirm, print_error, print_info, print_success, report, run_guarded
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.import_export_service import import_export_service


def _clean_path(raw):
    return str(raw or "").strip().strip('"').strip("'")


def _default_path(name):
    return os.path.join(FILE_PATHS["export_dir"], name)


def export_users_flow():
    raw = ask("Output file (.csv or .json)", optional=True)
    path = _clean_path(raw) or _default_path("users.csv")
    if import_export_service.export_users(path):
        print_success(f"Users exported to {path}")
    else:
        print_error("Export failed. Check the file name and folder permissions.")


def export_books_flow():
    raw = ask("Output file (.json or .csv)", optional=True)
    path = _clean_path(raw) or _default_path("books.json")
    if import_export_service.export_books(path):
        print_success(f"Books exported to {path}")
    else:
        print_error("Export failed. Check the file name and folder permissions.")


def import_users_flow():
    path = _clean_path(ask("Input file (.json or .csv)"))
    if not os.path.isfile(path):
        print_error("File not found.")
        return
    report(*import_export_service.import_users(path))


def import_books_flow():
    path = _clean_path(ask("Input file (.json or .csv)"))
    if not os.path.isfile(path):
        print_error("File not found.")
        return
    report(*import_export_service.import_books(path))


def backup_now_flow():
    path = backup_service.backup_database()
    if path:
        print_success(f"Backup created: {path}")
    else:
        print_error("Backup failed. See logs/system.log for details.")


def list_backups_flow():
    backups = backup_service.list_backups()
    if not backups:
        print_info("No backups available.")
        return
    for index, path in enumerate(backups, start=1):
        print(f"  [{index}] {os.path.basename(path)}")


def restore_flow():
    backups = backup_service.list_backups()
    if not backups:
        print_info("No backups available.")
        return
    list_backups_flow()
    raw = ask("Backup number to restore")
    if not raw.isdigit() or not 1 <= int(raw) <= len(backups):
        print_error("Invalid backup number.")
        return
    if not confirm("This replaces the current database (a safety copy is made first). Continue?"):
        print_info("Restore cancelled.")
        return
    if backup_service.restore_database(backups[int(raw) - 1]):
        print_success("Database restored successfully.")
    else:
        print_error("Restore failed. The current data may be unchanged; see logs/system.log.")


def run_data_menu():
    if not auth_service.is_admin():
        print_error("Administrator privileges are required.")
        return
    while True:
        choice = choose(
            "DATA MANAGEMENT",
            [
                ("1", "e", "Export users (CSV or JSON)"),
                ("2", "o", "Export books (JSON or CSV)"),
                ("3", "i", "Import users (JSON or CSV)"),
                ("4", "m", "Import books (JSON or CSV)"),
                ("5", "b", "Create a backup now"),
                ("6", "l", "List backups"),
                ("7", "r", "Restore from a backup"),
                ("0", "x", "Back to administrator menu"),
            ],
        )
        if choice == "0":
            return
        actions = {
            "1": export_users_flow,
            "2": export_books_flow,
            "3": import_users_flow,
            "4": import_books_flow,
            "5": backup_now_flow,
            "6": list_backups_flow,
            "7": restore_flow,
        }
        run_guarded(actions[choice])
