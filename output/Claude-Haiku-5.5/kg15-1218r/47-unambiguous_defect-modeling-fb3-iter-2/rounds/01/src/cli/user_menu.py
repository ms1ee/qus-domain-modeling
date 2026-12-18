"""Regular user menu: borrow, return, reserve and query functions."""
from cli.book_menu import search_books_interactive, show_book_status
from cli.menu_utils import ensure_logged_in, print_header, print_rows, read_valid, run_menu
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from utils.validators import validator

LOAN_COLUMNS = [
    ("BookId", "Book ID", 14), ("BookName", "Title", 26), ("BorrowTime", "Borrowed", 11),
    ("due_date", "Due", 11), ("status", "Status", 10),
]
RESERVE_COLUMNS = [
    ("BookId", "Book ID", 14), ("BookName", "Title", 26), ("status", "Queue", 10),
]


def _current_id():
    return auth_service.current_user.student_id


def _ask_book_id():
    return read_valid("Book ID (0 to cancel): ", validator.validate_book_id)


def _borrow():
    if not ensure_logged_in():
        return
    bid = _ask_book_id()
    if bid is None:
        return
    ok, msg = borrow_service.borrow_book(_current_id(), bid)
    print(f"  {msg}")


def _return():
    if not ensure_logged_in():
        return
    bid = _ask_book_id()
    if bid is None:
        return
    ok, msg = borrow_service.return_book(_current_id(), bid)
    print(f"  {msg}")


def _reserve():
    if not ensure_logged_in():
        return
    bid = _ask_book_id()
    if bid is None:
        return
    ok, msg = borrow_service.reserve_book(_current_id(), bid)
    print(f"  {msg}")


def _cancel_reservation():
    if not ensure_logged_in():
        return
    bid = _ask_book_id()
    if bid is None:
        return
    ok, msg = borrow_service.cancel_reservation(_current_id(), bid)
    print(f"  {msg}")


def _history():
    if not ensure_logged_in():
        return
    history = borrow_service.get_user_history(_current_id())
    print_header("MY CIRCULATION HISTORY")
    print("  -- Currently borrowed --")
    print_rows(history["borrowed"], LOAN_COLUMNS)
    print("  -- Reservations --")
    print_rows(history["reserved"], RESERVE_COLUMNS)
    print("  -- Past records (returned) --")
    print_rows(history["returned"], [
        ("BookId", "Book ID", 14), ("BookName", "Title", 26),
        ("BorrowTime", "Borrowed", 11), ("ReturnTime", "Returned", 11),
    ])


def run_user_menu():
    if not ensure_logged_in():
        return
    options = [
        ("1", "Borrow a book", _borrow),
        ("2", "Return a book", _return),
        ("3", "Reserve a book (queue when out of stock)", _reserve),
        ("4", "Cancel a reservation", _cancel_reservation),
        ("5", "Search books", search_books_interactive),
        ("6", "My circulation history", _history),
        ("7", "Book status query", lambda: show_book_status(auth_service.is_admin())),
    ]
    name = auth_service.current_user.name
    run_menu(f"USER MENU - {name}", options, back_label="Log out", help_topic="functions")
