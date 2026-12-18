"""Regular user menu: borrow, return, reserve and query functions."""

from services.auth_service import auth_service
from services.borrow_service import borrow_service
from ui.console import Menu, MenuItem, ask, confirm, print_result, print_section
from ui.views import (
    book_status_flow,
    current_student_id,
    history_flow,
    require_login,
    search_books_flow,
)
from utils.validators import validator


def borrow_flow():
    if not require_login():
        return
    book_id = ask("Enter Book ID", check=validator.validate_book_id)
    if book_id is None:
        print("Borrow cancelled.")
        return
    ok, message = borrow_service.borrow_book(current_student_id(), book_id)
    print_result(ok, message)


def return_flow():
    if not require_login():
        return
    book_id = ask("Enter Book ID to return", check=validator.validate_book_id)
    if book_id is None:
        print("Return cancelled.")
        return
    ok, message = borrow_service.return_book(current_student_id(), book_id)
    print_result(ok, message)


def reserve_flow():
    if not require_login():
        return
    book_id = ask("Enter Book ID to reserve", check=validator.validate_book_id)
    if book_id is None:
        print("Reservation cancelled.")
        return
    ok, message = borrow_service.reserve_book(current_student_id(), book_id)
    print_result(ok, message)


def cancel_reservation_flow():
    if not require_login():
        return
    book_id = ask("Enter Book ID of the reservation to cancel", check=validator.validate_book_id)
    if book_id is None:
        print("Cancellation aborted.")
        return
    if not confirm(f"Cancel your reservation for book {book_id}?"):
        print("Cancellation aborted.")
        return
    ok, message = borrow_service.cancel_reservation(current_student_id(), book_id)
    print_result(ok, message)


def run_user_menu():
    """Show the regular user menu. Requires a logged-in user."""
    if not require_login():
        return
    user = auth_service.current_user
    Menu(
        f"USER MENU - {user.name} ({user.student_id})",
        [
            MenuItem("b", "Borrow a book", borrow_flow),
            MenuItem("r", "Return a book", return_flow),
            MenuItem("v", "Reserve a book (queue)", reserve_flow),
            MenuItem("c", "Cancel a reservation", cancel_reservation_flow),
            MenuItem("s", "Search books", search_books_flow),
            MenuItem("k", "Book status query", book_status_flow),
            MenuItem("m", "My circulation history", history_flow),
        ],
        back_label="Logout",
    ).run()
