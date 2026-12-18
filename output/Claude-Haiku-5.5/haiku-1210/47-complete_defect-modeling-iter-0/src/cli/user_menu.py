"""Regular user menu: borrow, return, reserve, query and account functions."""
from cli.console import ask_new_password, ask_valid, print_header, print_table, run_menu
from cli.views import (
    book_search_flow,
    book_status_flow,
    print_history,
    print_reservations,
    print_loans,
)
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.validators import validator


def _require_login():
    user = auth_service.current_user
    if user is None:
        print("  Please log in first.")
        return None
    return user


def borrow_flow():
    user = _require_login()
    if user is None:
        return
    print_header("Borrow a Book")
    book_id = ask_valid("Book ID: ", validator.validate_book_id)
    ok, message = borrow_service.borrow_book(user.student_id, book_id)
    print(f"  {message}")


def return_flow():
    user = _require_login()
    if user is None:
        return
    print_header("Return a Book")
    book_id = ask_valid("Book ID: ", validator.validate_book_id)
    ok, message = borrow_service.return_book(user.student_id, book_id)
    print(f"  {message}")


def reserve_flow():
    user = _require_login()
    if user is None:
        return
    print_header("Reserve an Out-of-Stock Book")
    book_id = ask_valid("Book ID: ", validator.validate_book_id)
    ok, message, _queue_no = borrow_service.reserve_book(user.student_id, book_id)
    print(f"  {message}")


def cancel_reservation_flow():
    user = _require_login()
    if user is None:
        return
    print_header("Cancel a Reservation")
    book_id = ask_valid("Book ID: ", validator.validate_book_id)
    ok, message = borrow_service.cancel_reservation(user.student_id, book_id)
    print(f"  {message}")


def my_records_flow():
    user = _require_login()
    if user is None:
        return
    records = borrow_service.get_user_records(user.student_id)
    print_header("Currently Borrowed Books")
    print_loans(records["borrowed"])
    print_header("Current Reservations")
    print_reservations(records["reserved"])
    print_header("Past Borrowing History")
    print_history(records["history"])


def change_password_flow():
    user = _require_login()
    if user is None:
        return
    print_header("Change My Password")
    password = ask_new_password()
    ok, message = user_service.update_user(user.student_id, password=password)
    print(f"  {message}")
    if ok:
        user.password = user_service.get_user_by_id(user.student_id).password


def run_user_menu():
    user = _require_login()
    if user is None:
        return
    items = [
        (1, "bo", "Borrow a book", borrow_flow),
        (2, "re", "Return a book", return_flow),
        (3, "rs", "Reserve an out-of-stock book", reserve_flow),
        (4, "cr", "Cancel a reservation", cancel_reservation_flow),
        (5, "my", "My circulation records", my_records_flow),
        (6, "se", "Search books", book_search_flow),
        (7, "st", "Book status", book_status_flow),
        (8, "pw", "Change my password", change_password_flow),
    ]
    run_menu(f"USER MENU - {user.name} ({user.student_id})", items, back_label="Logout", back_shortcut="b")
