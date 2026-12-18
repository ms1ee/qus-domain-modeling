"""Administrator main menu, statistics and data management."""
import os

from config.settings import FILE_PATHS
from services.backup_service import backup_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from ui.book_menu import run_book_management
from ui.circulation_menu import run_circulation_management, run_user_dashboard
from ui.console import MenuItem, ask_field, confirm, print_result, run_menu
from ui.formatters import print_book_table
from ui.user_menu import run_user_management
from utils.chart_generator import chart_generator
from utils.validators import clean_text


def run_admin_menu():
    run_menu("ADMINISTRATOR MENU", [
        MenuItem("1", "u", "User management", run_user_management),
        MenuItem("2", "k", "Book management", run_book_management),
        MenuItem("3", "c", "Circulation management", run_circulation_management),
        MenuItem("4", "s", "System statistics and charts", run_statistics),
        MenuItem("5", "d", "Data management (backup, import/export)", run_data_management),
        MenuItem("6", "r", "Regular user functions", run_user_dashboard),
    ], back_label="Logout")


def run_statistics():
    summary = stats_service.get_summary()
    print("\n  === System statistics ===")
    print(f"  Total books        : {summary['total_books']}")
    print(f"  Total users        : {summary['total_users']}")
    print(f"  Current loans      : {summary['active_loans']}")
    print(f"  Reservations       : {summary['reservations']}")

    print("\n  Books with insufficient stock (fewer than 5 copies):")
    low = summary["low_stock"]
    if not low:
        print("     None")
    for book in low:
        print(f"     {book.book_name} (ID: {book.book_id}) - stock: {book.num_storage}")

    print("\n  Circulation frequency (highest first):")
    frequency = summary["circulation_frequency"]
    if not frequency:
        print("     No data")
    for row in frequency:
        print(f"     {row['BookName']} (ID: {row['BookId']}) - {row['Times']} time(s)")

    if confirm("Generate PNG charts now (saved to data/charts)?"):
        paths = chart_generator.generate_statistics_charts()
        if paths:
            for path in paths:
                print_result(True, f"Chart saved: {path}")
        else:
            print_result(False, "No charts were generated (no data or matplotlib unavailable).")


def _path_validator(value):
    if clean_text(value) is None:
        return False, "Path cannot be empty."
    return True, ""


def _backup_now():
    path = backup_service.create_backup()
    if path:
        print_result(True, f"Backup created: {path}")


def _list_backups():
    backups = backup_service.list_backups()
    print("\n  Available backups (newest first):")
    if not backups:
        print("     None")
    for index, path in enumerate(backups, start=1):
        print(f"     {index}. {path}")
    return backups


def _restore_backup():
    backups = _list_backups()
    choice = ask_field("Backup number from the list, or a full file path", _path_validator)
    if choice.isdigit() and 1 <= int(choice) <= len(backups):
        path = backups[int(choice) - 1]
    else:
        path = choice
    if not confirm("Restoring replaces ALL current library data. Continue?"):
        print("  Restore cancelled.")
        return
    ok, msg = backup_service.restore_backup(path)
    print_result(ok, msg)


def _export_users():
    path = ask_field("Output file path (Enter for default)", _path_validator, optional=True)
    result = data_io_service.export_users_csv(path)
    if result:
        print_result(True, f"Users exported to {result}")


def _export_books_json():
    path = ask_field("Output file path (Enter for default)", _path_validator, optional=True)
    result = data_io_service.export_books_json(path)
    if result:
        print_result(True, f"Books exported to {result}")


def _export_books_csv():
    path = ask_field("Output file path (Enter for default)", _path_validator, optional=True)
    result = data_io_service.export_books_csv(path)
    if result:
        print_result(True, f"Books exported to {result}")


def _import_users():
    path = ask_field("Path to a JSON or CSV file of users", _path_validator)
    ok, msg = data_io_service.import_users(os.path.expanduser(path))
    print_result(ok, msg)


def _import_books():
    path = ask_field("Path to a JSON or CSV file of books", _path_validator)
    ok, msg = data_io_service.import_books(os.path.expanduser(path))
    print_result(ok, msg)


def _clean_charts():
    removed = chart_generator.cleanup_old_charts(days=30)
    print_result(True, f"Removed {removed} chart file(s) older than 30 days from {FILE_PATHS['chart_dir']}.")


def run_data_management():
    run_menu("DATA MANAGEMENT", [
        MenuItem("1", "p", "Back up database now", _backup_now),
        MenuItem("2", "l", "List backups", _list_backups),
        MenuItem("3", "r", "Restore database from backup", _restore_backup),
        MenuItem("4", "e", "Export users to CSV", _export_users),
        MenuItem("5", "j", "Export books to JSON", _export_books_json),
        MenuItem("6", "w", "Export books to CSV", _export_books_csv),
        MenuItem("7", "i", "Import users (JSON/CSV)", _import_users),
        MenuItem("8", "g", "Import books (JSON/CSV)", _import_books),
        MenuItem("9", "x", "Clean up old chart files", _clean_charts),
    ])
