"""Data import/export and backup/recovery for administrators."""
from cli.console import Menu, MenuItem, ask, confirm, pause, print_header, report_result
from cli.help_menu import show_help_menu
from services.data_service import data_service
from utils.backup import backup_manager
from utils.validators import clean_text


def _report_export(path, label):
    if path:
        report_result(True, f"{label} exported to {path}")
    else:
        report_result(False, f"{label} export failed. See logs/system.log.")
    pause()


def export_users_action():
    print_header("Export Users (CSV)")
    _report_export(data_service.export_users_csv(), "User data")


def export_books_json_action():
    print_header("Export Books (JSON)")
    _report_export(data_service.export_books_json(), "Book data")


def export_books_csv_action():
    print_header("Export Books (CSV)")
    _report_export(data_service.export_books_csv(), "Book data")


def import_books_action():
    print_header("Import Books (JSON or CSV)")
    path = clean_text(ask("Path to the file, e.g. data/export/books.json"))
    ok, message = data_service.import_books(path)
    report_result(ok, message)
    pause()


def import_users_action():
    print_header("Import Users (JSON or CSV)")
    path = clean_text(ask("Path to the file, e.g. evaluation/test_users.json"))
    ok, message = data_service.import_users(path)
    report_result(ok, message)
    pause()


def run_data_menu():
    menu = Menu(
        "DATA IMPORT / EXPORT",
        [
            MenuItem("1", "u", "Export users to CSV", export_users_action),
            MenuItem("2", "j", "Export books to JSON", export_books_json_action),
            MenuItem("3", "v", "Export books to CSV", export_books_csv_action),
            MenuItem("4", "i", "Import books (JSON/CSV)", import_books_action),
            MenuItem("5", "m", "Import users (JSON/CSV)", import_users_action),
        ],
        back_label="Back to administrator menu",
        back_shortcut="b",
        help_callback=show_help_menu,
    )
    menu.run()


def create_backup_action():
    print_header("Create Backup")
    path = backup_manager.create_backup()
    if path:
        report_result(True, f"Backup created: {path}")
    else:
        report_result(False, "Backup could not be created. See logs/system.log.")
    pause()


def list_backups_action():
    print_header("Available Backups")
    backups = backup_manager.list_backups()
    if not backups:
        print("  No backup files found in data/backup.")
    for path in backups:
        print(f"  {path}")
    pause()


def restore_backup_action():
    print_header("Restore From Backup")
    path = clean_text(ask("Backup file path, e.g. data/backup/library_backup_YYYYmmdd_HHMMSS.db"))
    if not confirm("Restoring replaces the current data. Continue?"):
        print("Restore cancelled.")
        pause()
        return
    ok = backup_manager.restore_backup(path)
    report_result(ok, "Data restored from backup." if ok else "Restore failed. See messages above.")
    pause()


def run_backup_menu():
    menu = Menu(
        "BACKUP AND RECOVERY",
        [
            MenuItem("1", "n", "Create backup now", create_backup_action),
            MenuItem("2", "l", "List backup files", list_backups_action),
            MenuItem("3", "r", "Restore from a backup file", restore_backup_action),
        ],
        back_label="Back to administrator menu",
        back_shortcut="b",
        help_callback=show_help_menu,
    )
    menu.run()
