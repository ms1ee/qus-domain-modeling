"""Regular user menu: borrow, return, reserve and query."""

from services.auth_service import auth_service
from services.borrow_service import borrow_service
from ui.book_menu import search_books_interactive, show_book_status
from ui.console import pause, print_header, print_table, prompt_text
from ui.menu import MenuItem, run_menu
from utils.validators import validator


def _current_student_id():
    user = auth_service.current_user
    return user.student_id if user is not None else ""


def _borrow():
    book_id = prompt_text("Book ID to borrow", validate=validator.validate_book_id)
    ok, message = borrow_service.borrow_book(_current_student_id(), book_id)
    print(message)


def _return():
    book_id = prompt_text("Book ID to return", validate=validator.validate_book_id)
    ok, message = borrow_service.return_book(_current_student_id(), book_id)
    print(message)


def _reserve():
    book_id = prompt_text("Book ID to reserve", validate=validator.validate_book_id)
    ok, message = borrow_service.reserve_book(_current_student_id(), book_id)
    print(message)


def _cancel_reservation():
    book_id = prompt_text("Book ID of the reservation to cancel", validate=validator.validate_book_id)
    ok, message = borrow_service.cancel_reservation(_current_student_id(), book_id)
    print(message)


def _history():
    data = borrow_service.get_user_circulation(_current_student_id())
    print_header("MY CIRCULATION HISTORY")
    print("\n[Currently borrowed]")
    rows = []
    for record in data["borrowing"]:
        status = (
            f"OVERDUE by {record['overdue_days']} day(s)"
            if record["overdue_days"] > 0
            else "Within loan period"
        )
        rows.append([record["BookId"], record["BookName"], record["BorrowTime"], status])
    print_table(["Book ID", "Title", "Borrowed on", "Status"], rows)

    print("\n[Reservations]")
    rows = [
        [record["BookId"], record["BookName"], record["BorrowTime"], record["BookingState"]]
        for record in data["reservations"]
    ]
    print_table(["Book ID", "Title", "Reserved on", "Queue number"], rows)

    print("\n[Past records]")
    rows = [
        [record["BookId"], record["BookName"], record["BorrowTime"], record["ReturnTime"]]
        for record in data["history"]
    ]
    print_table(["Book ID", "Title", "Borrowed on", "Returned on"], rows)
    pause()


def run_user_menu():
    user = auth_service.current_user
    if user is None:
        print("Please log in first.")
        return
    items = [
        MenuItem("Borrow a book", _borrow, "b"),
        MenuItem("Return a book", _return, "t"),
        MenuItem("Reserve an out-of-stock book", _reserve, "v"),
        MenuItem("Cancel a reservation", _cancel_reservation, "c"),
        MenuItem("Search books", search_books_interactive, "s"),
        MenuItem("Book status", show_book_status, "d"),
        MenuItem("My circulation history", _history, "m"),
    ]
    run_menu(f"USER MENU - {user.name} ({user.student_id})", items, back_label="Back to previous menu")
