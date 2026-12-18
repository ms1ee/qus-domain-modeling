"""Administrator main menu with circulation, statistics and data-management sub-menus."""
import os

from cli import book_menu, user_admin_menu, user_menu
from cli.common import (
    confirm,
    print_error,
    print_header,
    print_info,
    print_success,
    print_table,
    prompt,
    read_valid,
    run_menu,
)
from config.settings import FILE_PATHS
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from utils.backup import backup_manager
from utils.validators import validator


def _report(ok, message):
    if ok:
        print_success(message)
    else:
        print_error(message)


# ----- circulation -----------------------------------------------------------
def list_loans_flow():
    print_table(
        borrow_service.get_active_loans(),
        [("StudentId", "Student ID"), ("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed on")],
    )


def list_reservations_flow():
    print_table(
        borrow_service.get_reservations(),
        [("BookId", "Book ID"), ("BookingState", "Queue No."), ("StudentId", "Student ID"),
         ("BookName", "Title"), ("RequestTime", "Requested on")],
    )


def cancel_reservation_flow():
    print_header("Cancel Reservation")
    student_id = read_valid("Student ID: ", validator.validate_student_id)
    book_id = read_valid("Book ID: ", validator.validate_book_id)
    ok, message = borrow_service.cancel_reservation(student_id, book_id)
    _report(ok, message)


def run_circulation_menu():
    items = [
        ("l", "List active loans", list_loans_flow),
        ("v", "View reservation queues", list_reservations_flow),
        ("b", "Borrow on behalf of a user", lambda: user_menu.borrow_flow(use_default=False)),
        ("t", "Return on behalf of a user", lambda: user_menu.return_flow(use_default=False)),
        ("r", "Reserve on behalf of a user", lambda: user_menu.reserve_flow(use_default=False)),
        ("n", "Cancel a reservation", cancel_reservation_flow),
    ]
    run_menu("Circulation Management", items, back_label="Back to administrator menu")


# ----- statistics ------------------------------------------------------------
def show_summary_flow():
    print_header("System Statistics")
    totals = stats_service.get_totals()
    print_info(f"Total books          : {totals.get('total_books', 0)}")
    print_info(f"Total users          : {totals.get('total_users', 0)}")
    print_info(f"Current loans        : {totals.get('active_loans', 0)}")
    print_info(f"Current reservations : {totals.get('reservations', 0)}")
    print_info(f"Total copies (stock) : {totals.get('total_copies', 0)}")
    print_info(f"Copies available     : {totals.get('available_copies', 0)}")


def show_low_stock_flow():
    print_header("Books With Insufficient Stock (fewer than 5 copies)")
    print_table(stats_service.get_low_stock_books(), [("BookName", "Title"), ("NumStorage", "Current stock")])


def show_frequency_flow():
    print_header("Circulation Frequency Ranking")
    rows = stats_service.get_circulation_frequency()
    print_table(rows, [("BookId", "Book ID"), ("BookName", "Title"), ("Frequency", "Times borrowed")])


def generate_charts_flow():
    print_header("Generate Statistical Charts")
    paths = stats_service.build_charts()
    if not paths:
        print_error("No chart could be generated (no circulation data or a plotting error occurred).")
        return
    for path in paths:
        print_success(f"Chart saved: {path}")


def run_statistics_menu():
    items = [
        ("s", "Summary totals", show_summary_flow),
        ("l", "Low-stock books", show_low_stock_flow),
        ("f", "Circulation frequency ranking", show_frequency_flow),
        ("c", "Generate charts (PNG)", generate_charts_flow),
    ]
    run_menu("System Statistics", items, back_label="Back to administrator menu")


# ----- data import/export and backup ----------------------------------------
def _ask_format(default):
    value = prompt(f"Format csv/json [{default}]: ").lower() or default
    if value not in ("csv", "json"):
        print_error("Unsupported format. Use csv or json.")
        return None
    return value


def _ask_output_path(name, fmt):
    default = os.path.join(FILE_PATHS["export_dir"], f"{name}.{fmt}")
    return prompt(f"Output file [{default}]: ") or default


def export_users_flow():
    fmt = _ask_format("csv")
    if fmt:
        _report(*data_io_service.export_users(_ask_output_path("users", fmt), fmt))


def export_books_flow():
    fmt = _ask_format("json")
    if fmt:
        _report(*data_io_service.export_books(_ask_output_path("books", fmt), fmt))


def import_users_flow():
    path = prompt("Path to a .json or .csv user file: ")
    if not path:
        print_error("A file path is required.")
        return
    _report(*data_io_service.import_users(path))


def import_books_flow():
    path = prompt("Path to a .json or .csv book file: ")
    if not path:
        print_error("A file path is required.")
        return
    _report(*data_io_service.import_books(path))


def backup_now_flow():
    path = backup_manager.create_backup()
    if path:
        print_success(f"Backup created: {path}")
    else:
        print_error("Backup failed. See logs/system.log for details.")


def list_backups_flow():
    backups = backup_manager.list_backups()
    if not backups:
        print_info("No backups found in data/backup.")
        return
    for path in backups:
        print_info(path)


def restore_backup_flow():
    backups = backup_manager.list_backups()
    if not backups:
        print_error("No backups found in data/backup.")
        return
    default = backups[-1]
    path = prompt(f"Backup file [{default}]: ") or default
    if not confirm("Restoring replaces the current database contents."):
        print_info("Restore cancelled.")
        return
    _report(*backup_manager.restore_backup(path))


def run_data_menu():
    items = [
        ("u", "Export user data (CSV/JSON)", export_users_flow),
        ("b", "Export book data (JSON/CSV)", export_books_flow),
        ("i", "Import users from file", import_users_flow),
        ("m", "Import books from file", import_books_flow),
        ("k", "Backup database now", backup_now_flow),
        ("l", "List backups", list_backups_flow),
        ("r", "Restore database from backup", restore_backup_flow),
    ]
    run_menu("Data Import/Export and Backup", items, back_label="Back to administrator menu")


# ----- top-level admin menu --------------------------------------------------
def run_admin_menu():
    """Administrator main menu. Returns 'logout', 'exit' or None."""
    items = [
        ("u", "User management", user_admin_menu.run_user_management),
        ("b", "Book management", book_menu.run_book_management),
        ("c", "Circulation management", run_circulation_menu),
        ("s", "System statistics", run_statistics_menu),
        ("d", "Data import/export and backup", run_data_menu),
        ("r", "Regular user functions", lambda: user_menu.run_user_menu(back_result=None)),
    ]
    return run_menu("Administrator Menu", items, back_result="logout", back_label="Logout")
