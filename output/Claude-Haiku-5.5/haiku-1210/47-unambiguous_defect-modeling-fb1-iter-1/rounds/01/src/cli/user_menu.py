"""Regular user menu: borrow, return, reserve and query functions."""
from cli.book_menu import run_book_status, run_search_menu
from cli.console import (
    ask_new_password,
    ask_valid,
    confirm,
    current_student_id,
    print_header,
    print_message,
    print_table,
    prompt,
    require_login,
    run_menu,
)
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.user_service import user_service  # noqa: F401  (kept for admin flows)
from utils.validators import validator


def collect_new_user(ask_role=False):
    """Collect details for a new account. Returns a dict."""
    print_header("New account details")
    sid = ask_valid("Student ID (4-10 letters/digits)", validator.validate_student_id)
    name = ask_valid("Name (1-20 characters)", validator.validate_name)
    password = ask_new_password()
    tel = ask_valid("Contact phone or email (optional)", validator.validate_contact, allow_empty=True)
    is_admin = False
    if ask_role:
        is_admin = confirm("Grant administrator rights to this account?")
    return {
        "student_id": sid,
        "name": name,
        "password": password,
        "tel": tel or None,
        "is_admin": is_admin,
    }


def _book_summary(book_id):
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_message(False, "Book not found. Please check the book ID.")
        return None
    print(f"  '{book['BookName']}' by {book['Auth']} - available: {book['NumCanBorrow']}, "
          f"reserved: {book['NumBookinged']}")
    return book


def borrow_flow():
    if not require_login():
        return
    bid = ask_valid("Book ID", validator.validate_book_id)
    if _book_summary(bid) is None:
        return
    ok, msg = borrow_service.borrow_book(current_student_id(), bid)
    print_message(ok, msg)


def return_flow():
    if not require_login():
        return
    bid = ask_valid("Book ID to return", validator.validate_book_id)
    ok, msg = borrow_service.return_book(current_student_id(), bid)
    print_message(ok, msg)


def reserve_flow():
    if not require_login():
        return
    bid = ask_valid("Book ID to reserve", validator.validate_book_id)
    if _book_summary(bid) is None:
        return
    ok, msg = borrow_service.reserve_book(current_student_id(), bid)
    print_message(ok, msg)


def _format_loans(items):
    return [dict(item, Overdue="YES" if item.get("Overdue") else "no") for item in items]


def my_records():
    if not require_login():
        return
    data = borrow_service.get_user_loans(current_student_id())
    print_header("My circulation records")
    print("Currently borrowed:")
    print_table(_format_loans(data["borrowed"]),
                ["BookId", "BookName", "BorrowTime", "DueDate", "Overdue"])
    print("\nReservations (queue):")
    print_table(data["reservations"], ["BookId", "BookName", "BookingState"])
    print("\nPast returns:")
    print_table(data["history"], ["BookId", "BookName", "BorrowTime", "ReturnTime"])


def _user_help():
    print_header("Regular user help")
    print("  Borrow  : enter a book ID; limit is 3 books at a time, one copy per title.")
    print("  Return  : enter the book ID of a book you currently borrow.")
    print("  Reserve : when no copy is free, join the first-come queue for the book.")
    print("  Search  : find books by title, author, category, book ID or publisher.")
    print("  Records : see borrowed items (with due dates), reservations and history.")
    print("  Status  : view a book's details and its circulation status.")


def run_user_menu():
    if not require_login():
        return
    options = [
        ("w", "Borrow a book", borrow_flow),
        ("t", "Return a book", return_flow),
        ("v", "Reserve a book (queue)", reserve_flow),
        ("s", "Search books", run_search_menu),
        ("m", "My circulation records", my_records),
        ("k", "Book status query", run_book_status),
    ]
    name = auth_service.current_user["Name"]
    run_menu(f"User Menu - {name}", options, help_handler=_user_help)
