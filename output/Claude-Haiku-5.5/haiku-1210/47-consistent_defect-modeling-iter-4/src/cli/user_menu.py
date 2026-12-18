"""Regular user menu (borrow, return, reserve, query). Administrators can also use it."""
from cli import book_menu
from cli.common import (
    print_error,
    print_header,
    print_info,
    print_success,
    print_table,
    read_password_confirmed,
    read_valid,
    read_yes_no,
    run_menu,
)
from services.auth_service import auth_service
from services.borrow_service import STOCK_MESSAGE_PREFIX, borrow_service
from services.user_service import user_service
from utils.validators import validator

HISTORY_CURRENT = [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed on"),
                   ("DueDate", "Due date"), ("status", "Status")]
HISTORY_RETURNED = [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed on"),
                    ("ReturnTime", "Returned on"), ("status", "Status")]
HISTORY_RESERVED = [("BookId", "Book ID"), ("BookName", "Title"), ("BookingState", "Queue No."),
                    ("BorrowTime", "Requested on")]


def _default_student_id():
    user = auth_service.current_user
    return user.student_id if user else None


def _ask_student(use_default=True):
    default = _default_student_id() if use_default else None
    message = f"Student ID [{default}]: " if default else "Student ID: "
    return read_valid(message, validator.validate_student_id, default=default)


def _ask_book():
    return read_valid("Book ID: ", validator.validate_book_id)


def _report(ok, message):
    if ok:
        print_success(message)
    else:
        print_error(message)


def _do_reserve(student_id, book_id):
    ok, message = borrow_service.reserve_book(student_id, book_id)
    _report(ok, message)


def borrow_flow(use_default=True):
    print_header("Borrow a Book")
    student_id = _ask_student(use_default)
    book_id = _ask_book()
    ok, message = borrow_service.borrow_book(student_id, book_id)
    _report(ok, message)
    if not ok and message.startswith(STOCK_MESSAGE_PREFIX):
        if read_yes_no("Would you like to join the reservation queue for this book?"):
            _do_reserve(student_id, book_id)


def return_flow(use_default=True):
    print_header("Return a Book")
    student_id = _ask_student(use_default)
    book_id = _ask_book()
    ok, message = borrow_service.return_book(student_id, book_id)
    _report(ok, message)


def reserve_flow(use_default=True):
    print_header("Reserve a Book")
    student_id = _ask_student(use_default)
    book_id = _ask_book()
    _do_reserve(student_id, book_id)


def history_flow():
    print_header("My Circulation History")
    student_id = _ask_student(True)
    history = borrow_service.get_user_history(student_id)
    print("\nCurrently borrowed:")
    print_table(history["current"], HISTORY_CURRENT)
    print("\nReturned (past records):")
    print_table(history["returned"], HISTORY_RETURNED)
    print("\nReservation queue:")
    print_table(history["reservations"], HISTORY_RESERVED)


def book_status_flow():
    print_header("Book Status")
    book_menu.show_book_status(_ask_book())


def change_password_flow():
    print_header("Change Password")
    user = auth_service.current_user
    if user is None:
        print_error("You must be logged in to change your password.")
        return
    password = read_password_confirmed("New password: ")
    ok, message = user_service.change_password(user.student_id, password)
    _report(ok, message)


def query_menu():
    items = [
        ("s", "Search books", book_menu.search_flow),
        ("t", "Book status and circulation", book_status_flow),
        ("m", "My circulation history", history_flow),
    ]
    run_menu("Query Menu", items, back_label="Back to previous menu")


def run_user_menu(back_result="logout"):
    """Run the regular user menu. Returns 'logout', 'exit' or None."""
    items = [
        ("b", "Borrow a book", borrow_flow),
        ("r", "Return a book", return_flow),
        ("v", "Reserve a book", reserve_flow),
        ("e", "Query books and history", query_menu),
        ("p", "Change my password", change_password_flow),
    ]
    label = "Logout" if back_result == "logout" else "Back to administrator menu"
    return run_menu("User Menu", items, back_result=back_result, back_label=label)
