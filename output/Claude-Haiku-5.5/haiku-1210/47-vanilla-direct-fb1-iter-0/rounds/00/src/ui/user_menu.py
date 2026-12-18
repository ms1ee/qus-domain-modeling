"""Regular user menu: borrow, return, reserve and query functions."""

from services.auth_service import auth_service
from services.borrow_service import borrow_service
from ui.console import ask, run_menu, show_result
from ui.views import book_status_flow, print_history, search_books_flow
from utils.validators import validator


def _student_id():
    return auth_service.current_student_id()


def borrow_flow():
    book_id = ask("Enter book ID to borrow", validator.validate_book_id)
    ok, message = borrow_service.borrow_book(_student_id(), book_id)
    show_result(ok, message)


def return_flow():
    book_id = ask("Enter book ID to return", validator.validate_book_id)
    ok, message = borrow_service.return_book(_student_id(), book_id)
    show_result(ok, message)


def reserve_flow():
    book_id = ask("Enter book ID to reserve", validator.validate_book_id)
    ok, message = borrow_service.reserve_book(_student_id(), book_id)
    show_result(ok, message)


def cancel_reservation_flow():
    book_id = ask("Enter book ID of the reservation to cancel", validator.validate_book_id)
    ok, message = borrow_service.cancel_reservation(_student_id(), book_id)
    show_result(ok, message)


def history_flow():
    history = borrow_service.get_user_history(_student_id())
    print_history(history)


def run_user_menu():
    if not auth_service.is_logged_in():
        show_result(False, "Please log in first.")
        return
    items = [
        ("1", "br", "Borrow a book", borrow_flow),
        ("2", "rt", "Return a book", return_flow),
        ("3", "rv", "Reserve an out-of-stock book", reserve_flow),
        ("4", "cn", "Cancel a reservation", cancel_reservation_flow),
        ("5", "se", "Search books", search_books_flow),
        ("6", "st", "Book status", lambda: book_status_flow(is_admin=False)),
        ("7", "hi", "My borrowing history", history_flow),
    ]
    title = f"User Menu - {auth_service.current_user['Name']} ({_student_id()})"
    run_menu(title, items, exit_label="Log out")
