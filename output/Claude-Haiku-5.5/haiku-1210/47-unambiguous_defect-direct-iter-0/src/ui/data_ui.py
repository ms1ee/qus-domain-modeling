"""Data import/export and backup/recovery screens (administrators only)."""
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.data_service import data_service
from ui.console import (
    admin_only, ask_required, confirm, pause, print_error, print_header, print_info,
    print_ok, print_result,
)
from ui.menu import Menu, MenuOption


@admin_only
def export_users_flow():
    print_header("EXPORT USERS (CSV)")
    path = data_service.export_users_csv()
    if path:
        print_ok(f"Users exported to {path}")
    else:
        print_error("Export failed. Check the log file for details.")
    pause()


@admin_only
def export_books_flow():
    print_header("EXPORT BOOKS (JSON)")
    path = data_service.export_books_json()
    if path:
        print_ok(f"Books exported to {path}")
    else:
        print_error("Export failed. Check the log file for details.")
    pause()


@admin_only
def import_users_flow():
    print_header("IMPORT USERS (JSON or CSV)")
    path = ask_required("Path to the file: ")
    ok, message = data_service.import_users(path)
    print_result(ok, message)
    pause()


@admin_only
def import_books_flow():
    print_header("IMPORT BOOKS (JSON or CSV)")
    path = ask_required("Path to the file: ")
    ok, message = data_service.import_books(path)
    print_result(ok, message)
    pause()


def open_data_management():
    @admin_only
    def _open():
        Menu(
            "DATA IMPORT / EXPORT",
            [
                MenuOption("1", "e", "Export users (CSV)", export_users_flow),
                MenuOption("2", "j", "Export books (JSON)", export_books_flow),
                MenuOption("3", "u", "Import users (JSON/CSV)", import_users_flow),
                MenuOption("4", "p", "Import books (JSON/CSV)", import_books_flow),
            ],
        ).run()
    _open()


@admin_only
def backup_now_flow():
    print_header("CREATE BACKUP")
    path = backup_service.backup_database()
    if path:
        print_ok(f"Backup saved to {path}")
    else:
        print_error("Backup failed. Check the log file for details.")
    pause()


@admin_only
def list_backups_flow():
    print_header("AVAILABLE BACKUPS")
    backups = backup_service.list_backups()
    if not backups:
        print_info("No backups found in data/backup.")
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {path}")
    pause()


@admin_only
def restore_flow():
    print_header("RESTORE FROM BACKUP")
    backups = backup_service.list_backups()
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {path}")
    path = ask_required("Backup file path to restore: ")
    if not confirm("Restoring replaces all current data (a safety backup is made first)."):
        print_info("Restore cancelled.")
        pause()
        return
    if backup_service.restore_database(path):
        auth_service.refresh_current_user()
        print_ok("Database restored successfully.")
    else:
        print_error("Restore failed: the file is missing or is not a valid library backup.")
    pause()


@admin_only
def periodic_status_flow():
    print_header("AUTOMATIC BACKUP STATUS")
    state = "running" if backup_service.is_periodic_running() else "stopped"
    print(f"Periodic backup scheduler: {state}")
    pause()


def open_backup_management():
    @admin_only
    def _open():
        Menu(
            "BACKUP & RECOVERY",
            [
                MenuOption("1", "n", "Create backup now", backup_now_flow),
                MenuOption("2", "l", "List backups", list_backups_flow),
                MenuOption("3", "r", "Restore from backup", restore_flow),
                MenuOption("4", "s", "Automatic backup status", periodic_status_flow),
            ],
        ).run()
    _open()
