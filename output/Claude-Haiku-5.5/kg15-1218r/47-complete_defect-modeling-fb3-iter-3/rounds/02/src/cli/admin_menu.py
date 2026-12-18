"""Administrator main menu: circulation, statistics, data management and user functions."""
import os

from cli.book_menu import run_book_management
from cli.common import (ask_validated, confirm, ensure_admin, print_header, print_table,
                        read_input, run_menu)
from cli.user_admin_menu import run_user_management
from cli.user_menu import run_user_menu
from config.settings import FILE_PATHS, LIBRARY_SETTINGS
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from utils.validators import validator

LOAN_DAYS = LIBRARY_SETTINGS["loan_period_days"]
LOW_STOCK = LIBRARY_SETTINGS["low_stock_threshold"]


# ---------------- Circulation management ----------------

def _active_loans_flow():
    print_header("Active Loans")
    loans = borrow_service.get_all_loans()
    print_table(["Student ID", "Name", "Book ID", "Title", "Borrowed", "Due", "Status"],
                [[l.student_id, l.user_name, l.book_id, l.book_name, l.borrow_time,
                  l.due_date(LOAN_DAYS), "OVERDUE" if l.is_overdue(LOAN_DAYS) else "On time"]
                 for l in loans])


def _reservation_queue_flow():
    print_header("Reservation Queue")
    reservations = borrow_service.get_all_reservations()
    print_table(["Book ID", "Title", "Queue #", "Student ID", "Name", "Reserved on"],
                [[r.book_id, r.book_name, r.booking_state, r.student_id, r.user_name,
                  r.borrow_time] for r in reservations])


def _return_on_behalf_flow():
    print_header("Process Return")
    sid = ask_validated("Reader Student ID", validator.validate_student_id)
    bid = ask_validated("Book ID", validator.validate_book_id)
    ok, msg = borrow_service.return_book(sid, bid)
    print(msg)


def _cancel_reservation_on_behalf_flow():
    print_header("Cancel a Reservation")
    sid = ask_validated("Reader Student ID", validator.validate_student_id)
    bid = ask_validated("Book ID", validator.validate_book_id)
    if not confirm(f"Cancel the reservation of '{sid}' for book '{bid}'?"):
        print("  Cancelled.")
        return
    ok, msg = borrow_service.cancel_reservation(sid, bid)
    print(msg)


def run_circulation_management():
    if not ensure_admin():
        return
    run_menu("Circulation Management", [
        ("1", "l", "View active loans", _active_loans_flow),
        ("2", "q", "View reservation queue", _reservation_queue_flow),
        ("3", "r", "Process a book return", _return_on_behalf_flow),
        ("4", "c", "Cancel a reservation", _cancel_reservation_on_behalf_flow),
    ])


# ---------------- Statistics ----------------

def _overview_flow():
    print_header("System Overview")
    data = stats_service.get_overview()
    print_table(["Metric", "Value"], [
        ["Total book titles", data["books"]],
        ["Total registered users", data["users"]],
        ["Copies on shelf", data["copies_on_shelf"]],
        ["Copies available", data["available"]],
        ["Current loans", data["loans"]],
        ["Overdue loans", data["overdue"]],
        ["Current reservations", data["reservations"]],
    ])


def _insufficient_stock_flow():
    print_header(f"Books with Insufficient Stock (fewer than {LOW_STOCK} copies)")
    rows = stats_service.insufficient_stock()
    print_table(["Title", "Book ID", "Current stock"],
                [[r["BookName"], r["BookId"], r["NumStorage"]] for r in rows])


def _circulation_frequency_flow():
    print_header("Circulation Frequency (most borrowed first)")
    rows = stats_service.circulation_frequency()
    print_table(["Rank", "Book ID", "Title", "Times circulated"],
                [[i, r["BookId"], r["BookName"], r["Times"]] for i, r in enumerate(rows, 1)])


def _charts_flow():
    print_header("Generate Statistical Charts")
    paths = stats_service.generate_charts()
    if not paths:
        print("  No charts were generated (no data or matplotlib unavailable).")
        return
    for path in paths:
        print(f"  Saved: {path}")


def run_statistics():
    if not ensure_admin():
        return
    run_menu("System Statistics", [
        ("1", "o", "Overview", _overview_flow),
        ("2", "s", "Books with insufficient stock", _insufficient_stock_flow),
        ("3", "f", "Circulation frequency", _circulation_frequency_flow),
        ("4", "c", "Generate charts (PNG)", _charts_flow),
    ])


# ---------------- Data management ----------------

def _export_users_flow():
    path = data_io_service.export_users_csv()
    print(f"Users exported to {path}" if path else "Export failed. See the system log.")


def _export_books_flow():
    path = data_io_service.export_books_json()
    print(f"Books exported to {path}" if path else "Export failed. See the system log.")


def _import_users_flow():
    path = read_input("Path to a .json or .csv user file: ")
    ok, msg = data_io_service.import_users(path)
    print(msg)


def _import_books_flow():
    path = read_input("Path to a .json or .csv book file: ")
    ok, msg = data_io_service.import_books(path)
    print(msg)


def _backup_now_flow():
    path = backup_service.backup_database()
    print(f"Backup created: {path}" if path else "Backup failed. See the system log.")


def _list_backups_flow():
    print_header("Available Backups")
    backups = backup_service.list_backups()
    print_table(["File"], [[b] for b in backups])


def _restore_flow():
    print_header("Restore From Backup")
    path = read_input("Path of the backup file (.db): ")
    print("  WARNING: restoring replaces the current database contents.")
    if not confirm("Are you sure you want to restore this backup?"):
        print("  Restore cancelled.")
        return
    ok, msg = backup_service.restore_database(path)
    print(msg)


def _view_log_flow():
    print_header("Recent System Log (last 20 lines)")
    try:
        with open(FILE_PATHS["log_file"], "r", encoding="utf-8") as handle:
            lines = handle.readlines()[-20:]
        for line in lines:
            print("  " + line.rstrip())
        if not lines:
            print("  (log is empty)")
    except FileNotFoundError:
        print("  Log file not found yet.")
    except PermissionError:
        print("  Permission denied while reading the log file.")
    except OSError as exc:
        print(f"  Unable to read the log file: {exc}")


def run_data_management():
    if not ensure_admin():
        return
    run_menu("Data Management", [
        ("1", "u", "Export users (CSV)", _export_users_flow),
        ("2", "b", "Export books (JSON)", _export_books_flow),
        ("3", "i", "Import users (JSON/CSV)", _import_users_flow),
        ("4", "k", "Import books (JSON/CSV)", _import_books_flow),
        ("5", "a", "Back up database now", _backup_now_flow),
        ("6", "l", "List backups", _list_backups_flow),
        ("7", "r", "Restore database from backup", _restore_flow),
        ("8", "g", "View system log", _view_log_flow),
    ])


# ---------------- Administrator main menu ----------------

def run_admin_menu():
    """Administrator main menu. Permission is verified before showing it."""
    if not ensure_admin():
        return
    user = auth_service.current_user
    run_menu(f"Administrator Menu - {user.name} ({user.student_id})", [
        ("1", "u", "User management", run_user_management),
        ("2", "k", "Book management", run_book_management),
        ("3", "c", "Circulation management", run_circulation_management),
        ("4", "t", "System statistics", run_statistics),
        ("5", "d", "Data management (export/import/backup)", run_data_management),
        ("6", "r", "Regular user functions", run_user_menu),
    ])
