"""Regular user menu: borrow, return, reserve, cancel reservation, query and records."""
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.query_service import query_service
from ui.book_menu import book_status_flow, search_books_flow
from ui.console import (
    Menu,
    ask_value,
    ensure_logged_in,
    print_info,
    print_result,
    print_section,
    print_table,
)
from ui.help import show_help_menu
from utils.validators import validator

BORROWED_COLUMNS = [
    ("RecordId", "No.", 6),
    ("BookId", "Book ID", 16),
    ("BookName", "Title", 28),
    ("BorrowTime", "Borrowed", 12),
    ("DueDate", "Due date", 12),
    ("Status", "Status", 10),
]

RESERVATION_COLUMNS = [
    ("BookingState", "Queue", 7),
    ("BookId", "Book ID", 16),
    ("BookName", "Title", 28),
    ("BorrowTime", "Reserved on", 12),
]

HISTORY_COLUMNS = [
    ("RecordId", "No.", 6),
    ("BookId", "Book ID", 16),
    ("BookName", "Title", 28),
    ("BorrowTime", "Borrowed", 12),
    ("ReturnTime", "Returned", 12),
]


def _student_id():
    return auth_service.current_user.studentId


def _borrow_action():
    if not ensure_logged_in():
        return
    book_id = ask_value("Book ID to borrow: ", validator.validate_book_id)
    print_result(borrow_service.borrow_book(_student_id(), book_id))


def _return_action():
    if not ensure_logged_in():
        return
    book_id = ask_value("Book ID to return: ", validator.validate_book_id)
    print_result(borrow_service.return_book(_student_id(), book_id))


def _reserve_action():
    if not ensure_logged_in():
        return
    book_id = ask_value("Book ID to reserve: ", validator.validate_book_id)
    print_result(borrow_service.reserve_book(_student_id(), book_id))


def _cancel_reservation_action():
    if not ensure_logged_in():
        return
    book_id = ask_value("Book ID of the reservation to cancel: ", validator.validate_book_id)
    print_result(borrow_service.cancel_reservation(_student_id(), book_id))


def _records_action():
    if not ensure_logged_in():
        return
    data = query_service.get_user_circulation(_student_id())
    print_section("CURRENTLY BORROWED")
    print_table(data["borrowed"], BORROWED_COLUMNS)
    print_section("RESERVATIONS")
    print_table(data["reservations"], RESERVATION_COLUMNS)
    print_section("HISTORY (RETURNED BOOKS)")
    print_table(data["history"], HISTORY_COLUMNS)


def _search_action():
    if ensure_logged_in():
        search_books_flow()


def _status_action():
    if ensure_logged_in():
        book_status_flow()


def run_user_menu():
    """Show the regular user menu for the logged-in account."""
    if not ensure_logged_in():
        return
    user = auth_service.current_user
    print_info(f"Logged in as {user.name} ({user.studentId}).")
    Menu(
        f"USER MENU - {user.name} ({user.studentId})",
        [
            ("1", "bo", "Borrow book", _borrow_action),
            ("2", "re", "Return book", _return_action),
            ("3", "rs", "Reserve book (join queue)", _reserve_action),
            ("4", "cr", "Cancel reservation", _cancel_reservation_action),
            ("5", "qu", "Query books (search)", _search_action),
            ("6", "bs", "Book status query", _status_action),
            ("7", "mr", "My circulation records", _records_action),
        ],
        help_callback=show_help_menu,
        back_label="Back",
    ).run()
