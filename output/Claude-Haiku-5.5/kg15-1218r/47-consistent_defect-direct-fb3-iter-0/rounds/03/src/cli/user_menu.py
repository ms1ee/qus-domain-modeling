"""Regular user menu: borrow, return, reserve and query functions."""
from cli.book_menu import book_status_flow, search_books_menu
from cli.console import ask_field, print_section, print_table, print_title, read_secret, run_menu
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from utils.validators import validator

USER_OPTIONS = [
    ("1", "bo", "Borrow a book"),
    ("2", "re", "Return a book"),
    ("3", "rs", "Reserve an out-of-stock book / cancel a reservation"),
    ("4", "qu", "Query (history, search, book status)"),
    ("5", "pw", "Change my password"),
]

QUERY_OPTIONS = [
    ("1", "hi", "My circulation history"),
    ("2", "se", "Search books"),
    ("3", "st", "Book status"),
]


def _current_sid():
    return auth_service.current_user["StudentId"]


def _borrow_flow():
    sid = _current_sid()
    print_title("BORROW A BOOK")
    print(f"  Borrower: {sid}")
    bid = ask_field("Book ID", validator.validate_book_id)
    _ok, message = borrow_service.borrow_book(sid, bid)
    print(f"  {message}")


def _return_flow():
    sid = _current_sid()
    print_title("RETURN A BOOK")
    bid = ask_field("Book ID", validator.validate_book_id)
    _ok, message = borrow_service.return_book(sid, bid)
    print(f"  {message}")


def _reserve_flow():
    sid = _current_sid()
    print_title("RESERVATION")
    print("  [1] Reserve a book   [2] Cancel my reservation   [0] Back")
    choice = input("Select: ").strip()
    if choice not in ("1", "2"):
        print("  Cancelled.")
        return
    bid = ask_field("Book ID", validator.validate_book_id)
    if choice == "1":
        _ok, message = borrow_service.reserve_book(sid, bid)
    else:
        _ok, message = borrow_service.cancel_reservation(sid, bid)
    print(f"  {message}")


def _history_flow():
    sid = _current_sid()
    history = borrow_service.get_user_history(sid)
    print_section(f"Currently borrowed ({len(history['current'])})")
    print_table(history["current"], ["BookId", "BookName", "BorrowTime", "DueDate", "Status"])
    print_section(f"Returned books ({len(history['returned'])})")
    print_table(history["returned"], ["BookId", "BookName", "BorrowTime", "ReturnTime"])
    print_section(f"Reservations ({len(history['reservations'])})")
    print_table(history["reservations"], ["BookId", "BookName", "BookingState", "BorrowTime"])


def _password_flow():
    print_title("CHANGE PASSWORD")
    old = read_secret("Current password: ")
    new = ask_field("New password (6-32 characters)", validator.validate_password, secret=True)
    repeated = read_secret("Confirm new password: ")
    if new != repeated:
        print("  Passwords do not match. Password not changed.")
        return
    _ok, message = auth_service.change_password(old, new)
    print(f"  {message}")


def _query_menu():
    run_menu("QUERY MENU", QUERY_OPTIONS,
             {"1": _history_flow, "2": search_books_menu, "3": book_status_flow},
             back_label="Back to user menu")


def run_user_menu():
    if auth_service.current_user is None:
        print("  You must log in first.")
        return
    title = f"REGULAR USER MENU - {auth_service.current_user['Name']} ({_current_sid()})"
    handlers = {
        "1": _borrow_flow,
        "2": _return_flow,
        "3": _reserve_flow,
        "4": _query_menu,
        "5": _password_flow,
    }
    run_menu(title, USER_OPTIONS, handlers, back_label="Logout")
