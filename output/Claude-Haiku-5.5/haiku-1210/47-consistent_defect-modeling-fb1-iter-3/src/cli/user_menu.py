"""Regular user menu (also available to administrators)."""
from cli.common import ask_valid, run_menu
from cli.help_info import show_help_overview
from cli.views import search_books_interactive, show_book_status_interactive, show_user_records
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from utils.validators import validator


def _current_id():
    return auth_service.current_user["StudentId"]


def _ask_book_id():
    return ask_valid("Book ID (or /cancel)", validator.validate_book_id)


def borrow_action():
    bid = _ask_book_id()
    if bid is None:
        return
    ok, msg = borrow_service.borrow_book(_current_id(), bid)
    print(msg)


def return_action():
    bid = _ask_book_id()
    if bid is None:
        return
    ok, msg = borrow_service.return_book(_current_id(), bid)
    print(msg)


def reserve_action():
    bid = _ask_book_id()
    if bid is None:
        return
    ok, msg = borrow_service.reserve_book(_current_id(), bid)
    print(msg)


def my_records_action():
    show_user_records(_current_id())


def run_user_menu():
    user = auth_service.current_user
    if user is None:
        print("Please log in first.")
        return
    options = [
        ("1", "b", "Borrow book"),
        ("2", "r", "Return book"),
        ("3", "v", "Reserve an out-of-stock book"),
        ("4", "m", "My circulation records"),
        ("5", "s", "Search books"),
        ("6", "d", "Book status / details"),
        ("0", "", "Back"),
    ]
    handlers = {
        "1": borrow_action,
        "2": return_action,
        "3": reserve_action,
        "4": my_records_action,
        "5": search_books_interactive,
        "6": show_book_status_interactive,
    }
    run_menu(f"Main > User Menu ({user['Name']} - {user['StudentId']})", options, handlers,
             help_func=show_help_overview)
