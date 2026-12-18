"""Regular user menu (also reachable by administrators) and account registration."""
from cli.book_views import book_status_flow, search_books_menu
from cli.console import (MenuItem, ask, ask_password, ask_valid, print_result,
                         print_table, print_title, run_menu)
from cli.help_views import help_menu
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.validators import validator

RECORD_COLUMNS = [
    ("BookId", "Book ID"),
    ("BookName", "Title"),
    ("BorrowTime", "Borrow date"),
    ("DueDate", "Due date"),
    ("ReturnTime", "Return date"),
    ("Status", "Status"),
]


def _current_id():
    return auth_service.current_user["StudentId"]


def borrow_action():
    book_id = ask("Book ID to borrow")
    ok, msg = borrow_service.borrow_book(_current_id(), book_id)
    print_result(ok, msg)


def return_action():
    book_id = ask("Book ID to return")
    ok, msg = borrow_service.return_book(_current_id(), book_id)
    print_result(ok, msg)


def reserve_action():
    book_id = ask("Book ID to reserve")
    ok, msg = borrow_service.reserve_book(_current_id(), book_id)
    print_result(ok, msg)


def cancel_reservation_action():
    book_id = ask("Book ID of the reservation to cancel")
    ok, msg = borrow_service.cancel_reservation(_current_id(), book_id)
    print_result(ok, msg)


def my_records_action():
    records = borrow_service.get_user_records(_current_id())
    if records is None:
        print_result(False, "Could not load your circulation records.")
        return
    print_title("Currently borrowed")
    print_table(records["borrowed"], RECORD_COLUMNS)
    print_title("Reservations")
    print_table(records["reservations"], RECORD_COLUMNS)
    print_title("Past records (returned)")
    print_table(records["history"], RECORD_COLUMNS)


def register_flow():
    """Register a new regular account (used from the main menu and by administrators)."""
    print_title("New user registration")
    student_id = ask_valid("Student ID (4-20 letters/digits)", validator.validate_student_id)
    name = ask_valid("Name (1-20 characters)", validator.validate_name)
    password = ask_password("Password (6-20 characters, no spaces)")
    tel = ask_valid("Contact phone or email (optional)", validator.validate_tel, allow_empty=True)
    ok, msg = user_service.register_user(student_id, name, password, tel or None)
    print_result(ok, msg)


def user_menu(top_level=True):
    """Regular user menu: borrow, return, reserve, query."""
    user = auth_service.current_user
    if user is None:
        return
    items = [
        MenuItem("1", "Borrow a book", borrow_action, "o"),
        MenuItem("2", "Return a book", return_action, "r"),
        MenuItem("3", "Reserve a book (join the queue)", reserve_action, "v"),
        MenuItem("4", "Cancel a reservation", cancel_reservation_action, "c"),
        MenuItem("5", "Search books", search_books_menu, "s"),
        MenuItem("6", "My circulation records", my_records_action, "m"),
        MenuItem("7", "Book status query", book_status_flow, "k"),
    ]
    run_menu(
        f"User Menu - {user['Name']} ({user['StudentId']})",
        items,
        back_label="Logout" if top_level else "Back to previous menu",
        help_action=help_menu,
    )
