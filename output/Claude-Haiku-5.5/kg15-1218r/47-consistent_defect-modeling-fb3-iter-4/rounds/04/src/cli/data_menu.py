"""Data import/export and backup/restore (administrator)."""
import os

from cli.console import (CANCEL_TOKEN, MenuOption, admin_required, ask, ask_confirm, print_error,
                         print_header, print_info, print_result, run_menu)
from config.settings import FILE_PATHS
from services.backup_service import backup_service
from services.import_export_service import import_export_service


def _ask_file_path() -> str | None:
    raw = ask(f"File path (relative to the project root or absolute) [{CANCEL_TOKEN} to cancel]: ")
    if raw == CANCEL_TOKEN or raw == "":
        return None
    if os.path.isabs(raw):
        return raw
    if os.path.exists(raw):
        return os.path.abspath(raw)
    return os.path.join(FILE_PATHS["project_root"], raw)


def _show_export_result(path: str | None, label: str) -> None:
    if path:
        print_result(True, f"{label} exported to {path}")
    else:
        print_result(False, f"{label} export failed. Check the destination folder permissions.")


@admin_required
def export_users() -> None:
    print_header("Export Users (CSV)")
    _show_export_result(import_export_service.export_users_csv(), "User data")


@admin_required
def export_books() -> None:
    print_header("Export Books (JSON)")
    _show_export_result(import_export_service.export_books_json(), "Book data")


@admin_required
def import_users() -> None:
    print_header("Import Users (JSON or CSV)")
    print_info("Records need: student_id, name, password, and optionally tel and is_admin.")
    path = _ask_file_path()
    if path is None:
        return
    ok, message = import_export_service.import_users(path)
    print_result(ok, message)


@admin_required
def import_books() -> None:
    print_header("Import Books (JSON or CSV)")
    print_info("Records need: title, book_id, author, and optionally category, publisher, "
               "publish_time, stock_quantity.")
    path = _ask_file_path()
    if path is None:
        return
    ok, message = import_export_service.import_books(path)
    print_result(ok, message)


@admin_required
def create_backup() -> None:
    print_header("Create Backup")
    path = backup_service.create_backup()
    if path:
        print_result(True, f"Backup created: {path}")
    else:
        print_result(False, "Backup failed. See logs/system.log for details.")


@admin_required
def restore_backup() -> None:
    print_header("Restore From Backup")
    backups = backup_service.list_backups()
    if not backups:
        print_info("No backup files found in data/backup.")
        return
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {os.path.basename(path)}")
    choice = ask(f"Select a backup number [{CANCEL_TOKEN} to cancel]: ")
    if choice == CANCEL_TOKEN or not choice.isdigit() or not (1 <= int(choice) <= len(backups)):
        if choice != CANCEL_TOKEN:
            print_error("Invalid selection.")
        return
    selected = backups[int(choice) - 1]
    if not ask_confirm("Restoring replaces the current data (a safety backup is made first)."):
        print_info("Restore cancelled.")
        return
    ok = backup_service.restore_backup(selected)
    print_result(ok, "Database restored successfully." if ok else "Restore failed. See logs/system.log.")


def run_data_menu() -> None:
    options = [
        MenuOption("Export users (CSV)", export_users, "e"),
        MenuOption("Export books (JSON)", export_books, "x"),
        MenuOption("Import users (JSON/CSV)", import_users, "i"),
        MenuOption("Import books (JSON/CSV)", import_books, "m"),
        MenuOption("Create backup now", create_backup, "b1"),
        MenuOption("Restore from backup", restore_backup, "r"),
    ]
    run_menu("Data Import / Export / Backup", options)
