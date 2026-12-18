"""Regular user menu: borrow, return, reserve, search and personal records."""

from services.borrow_service import borrow_service
from services.query_service import query_service
from ui.book_menu import search_books_flow, show_book_status_flow
from ui.console import (
    Menu,
    MenuItem,
    ask,
    print_table,
    print_title,
    report_result,
    require_login,
)
from utils.validators import validator


def borrow_flow():
    user = require_login()
    if user is None:
        return None
    book_id = ask("Book ID", validator.validate_book_id)
    ok, message = borrow_service.borrow_book(user.student_id, book_id)
    report_result(ok, message)
    return None


def return_flow():
    user = require_login()
    if user is None:
        return None
    book_id = ask("Book ID", validator.validate_book_id)
    ok, message = borrow_service.return_book(user.student_id, book_id)
    report_result(ok, message)
    return None


def reserve_flow():
    user = require_login()
    if user is None:
        return None
    book_id = ask("Book ID", validator.validate_book_id)
    ok, message = borrow_service.reserve_book(user.student_id, book_id)
    report_result(ok, message)
    return None


def cancel_reservation_flow():
    user = require_login()
    if user is None:
        return None
    book_id = ask("Book ID", validator.validate_book_id)
    ok, message = borrow_service.cancel_reservation(user.student_id, book_id)
    report_result(ok, message)
    return None


def records_flow():
    user = require_login()
    if user is None:
        return None
    records = borrow_service.get_user_records(user.student_id)
    print_title(f"Currently borrowed ({len(records['borrowed'])})")
    print_table(records["borrowed"], [
        ("BookId", "Book ID"), ("BookName", "Title"),
        ("BorrowTime", "Borrowed"), ("DueDate", "Due date"), ("Overdue", "Overdue"),
    ])
    print_title(f"Reservation queue ({len(records['reserved'])})")
    print_table(records["reserved"], [
        ("BookId", "Book ID"), ("BookName", "Title"), ("BookingState", "Queue no."),
    ])
    print_title(f"Returned history ({len(records['returned'])})")
    print_table(records["returned"], [
        ("BookId", "Book ID"), ("BookName", "Title"),
        ("BorrowTime", "Borrowed"), ("ReturnTime", "Returned"),
    ])
    return None


def build_user_menu() -> Menu:
    return Menu(
        "REGULAR USER MENU",
        [
            MenuItem("Borrow a book", borrow_flow, shortcut="bo"),
            MenuItem("Return a book", return_flow, shortcut="rt"),
            MenuItem("Reserve a book (queue)", reserve_flow, shortcut="rv"),
            MenuItem("Cancel a reservation", cancel_reservation_flow, shortcut="cr"),
            MenuItem("Search books", search_books_flow, shortcut="se"),
            MenuItem("Book status", show_book_status_flow, shortcut="bs"),
            MenuItem("My circulation records", records_flow, shortcut="rc"),
        ],
    )
