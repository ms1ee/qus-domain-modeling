"""Regular user menu: borrow, return, reserve, search and personal records."""
from cli.book_menu import book_status_interactive, print_books, search_books_interactive
from cli.helpers import (
    print_header,
    print_info,
    print_table,
    read_valid,
    report,
    require_login,
    run_menu,
)
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.query_service import query_service
from utils.validators import validator

LOAN_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
                ("DueDate", "Due date"), ("OverdueText", "Status")]
RETURNED_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
                    ("ReturnTime", "Returned")]
RESERVATION_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("Status", "Status"),
                       ("BorrowTime", "Reserved on")]


def borrow_book():
    sid = require_login()
    book_id = read_valid("Book ID to borrow: ", validator.validate_book_id)
    success, message = borrow_service.borrow_book(sid, book_id)
    report(success, message)


def return_book():
    sid = require_login()
    loans = borrow_service.get_active_loans(sid)
    if not loans:
        print_info("You have no books on loan.")
        return
    print_table(loans, LOAN_COLUMNS)
    book_id = read_valid("Book ID to return: ", validator.validate_book_id)
    success, message = borrow_service.return_book(sid, book_id)
    report(success, message)


def reserve_book():
    sid = require_login()
    book_id = read_valid("Book ID to reserve: ", validator.validate_book_id)
    success, message = borrow_service.reserve_book(sid, book_id)
    report(success, message)


def cancel_reservation():
    sid = require_login()
    reservations = borrow_service.get_reservations(sid)
    if not reservations:
        print_info("You have no reservations.")
        return
    print_table(reservations, RESERVATION_COLUMNS)
    book_id = read_valid("Book ID of the reservation to cancel: ", validator.validate_book_id)
    success, message = borrow_service.cancel_reservation(sid, book_id)
    report(success, message)


def my_records():
    sid = require_login()
    history = query_service.get_personal_history(sid)
    print_header("Currently borrowed books")
    print_table(history["borrowed"], LOAN_COLUMNS)
    print_header("Reservations")
    print_table(history["reservations"], RESERVATION_COLUMNS)
    print_header("Returned books (history)")
    print_table(history["returned"], RETURNED_COLUMNS)


def run():
    user = auth_service.current_user
    if user is None:
        raise RuntimeError("No user is logged in.")
    run_menu(
        f"User Menu - {user['Name']} ({user['StudentId']})",
        [
            ("a", "Borrow a book", borrow_book),
            ("r", "Return a book", return_book),
            ("v", "Reserve a book", reserve_book),
            ("c", "Cancel a reservation", cancel_reservation),
            ("s", "Search books", search_books_interactive),
            ("m", "My circulation records", my_records),
            ("k", "Book status query", book_status_interactive),
        ],
    )
