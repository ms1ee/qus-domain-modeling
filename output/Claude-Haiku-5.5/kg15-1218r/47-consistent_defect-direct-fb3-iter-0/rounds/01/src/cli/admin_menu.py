"""Administrator main menu and circulation management / statistics screens."""
from cli.book_menu import run_book_menu
from cli.console import (
    ask_field,
    confirm,
    pause_screen,
    print_section,
    print_table,
    print_title,
    run_menu,
)
from cli.data_menu import run_data_menu
from cli.user_menu import run_user_menu
from cli.user_mgmt_menu import run_user_management_menu
from config.settings import LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.statistics_service import statistics_service
from utils.validators import validator

ADMIN_OPTIONS = [
    ("1", "us", "User management"),
    ("2", "bk", "Book management"),
    ("3", "ci", "Circulation management"),
    ("4", "st", "System statistics and charts"),
    ("5", "da", "Data management (backup / import / export)"),
    ("6", "ru", "Regular user functions"),
]

CIRCULATION_OPTIONS = [
    ("1", "ll", "List active loans"),
    ("2", "ov", "List overdue loans"),
    ("3", "rq", "List reservation queues"),
    ("4", "bb", "Borrow a book on behalf of a student"),
    ("5", "rr", "Return a book on behalf of a student"),
    ("6", "cr", "Cancel a reservation on behalf of a student"),
]

LOAN_COLUMNS = ["StudentId", "BookId", "BookName", "BorrowTime", "DueDate", "Status"]


def _require_admin():
    if not auth_service.require_admin():
        print("  Permission denied: administrator access is required.")
        return False
    return True


def _list_loans():
    rows = borrow_service.get_active_loans()
    print_section(f"Active loans ({len(rows)})")
    print_table(rows, LOAN_COLUMNS)


def _list_overdue():
    rows = borrow_service.get_overdue_loans()
    print_section(f"Overdue loans ({len(rows)})")
    print_table(rows, LOAN_COLUMNS)


def _list_reservations():
    rows = borrow_service.get_all_reservations()
    print_section(f"Reservation queues ({len(rows)})")
    print_table(rows, ["BookId", "BookName", "BookingState", "StudentId", "BorrowTime"])


def _borrow_on_behalf():
    sid = ask_field("Student ID", validator.validate_student_id)
    bid = ask_field("Book ID", validator.validate_book_id)
    _ok, message = borrow_service.borrow_book(sid, bid)
    print(f"  {message}")


def _return_on_behalf():
    sid = ask_field("Student ID", validator.validate_student_id)
    bid = ask_field("Book ID", validator.validate_book_id)
    _ok, message = borrow_service.return_book(sid, bid)
    print(f"  {message}")


def _cancel_reservation_on_behalf():
    sid = ask_field("Student ID", validator.validate_student_id)
    bid = ask_field("Book ID", validator.validate_book_id)
    _ok, message = borrow_service.cancel_reservation(sid, bid)
    print(f"  {message}")


def circulation_menu():
    if not _require_admin():
        return
    handlers = {
        "1": _list_loans,
        "2": _list_overdue,
        "3": _list_reservations,
        "4": _borrow_on_behalf,
        "5": _return_on_behalf,
        "6": _cancel_reservation_on_behalf,
    }
    run_menu("CIRCULATION MANAGEMENT", CIRCULATION_OPTIONS, handlers)


def statistics_flow():
    if not _require_admin():
        return
    summary = statistics_service.get_summary()
    print_title("SYSTEM STATISTICS")
    print(f"  Total books        : {summary['total_books']}")
    print(f"  Total book copies  : {summary['total_stock']}")
    print(f"  Available copies   : {summary['available_copies']}")
    print(f"  Total users        : {summary['total_users']}")
    print(f"  Current loans      : {summary['active_loans']}")
    print(f"  Reservations       : {summary['reservations']}")
    print_section(f"Low stock books (fewer than {LOW_STOCK_THRESHOLD} copies)")
    print_table(statistics_service.get_low_stock_books(), ["BookName", "BookId", "NumStorage"])
    print_section("Circulation frequency (most borrowed first)")
    print_table(statistics_service.get_circulation_frequency(), ["BookName", "BookId", "Frequency"])
    if confirm("Generate statistical charts (PNG) into data/charts"):
        paths = statistics_service.generate_charts()
        if paths:
            for path in paths:
                print(f"  Chart saved: {path}")
        else:
            print("  No charts were generated (not enough data or an error occurred).")
    pause_screen()


def run_admin_menu():
    if not _require_admin():
        return
    title = f"ADMINISTRATOR MENU - {auth_service.current_user['Name']}"
    handlers = {
        "1": run_user_management_menu,
        "2": run_book_menu,
        "3": circulation_menu,
        "4": statistics_flow,
        "5": run_data_menu,
        "6": run_user_menu,
    }
    run_menu(title, ADMIN_OPTIONS, handlers, back_label="Logout")
