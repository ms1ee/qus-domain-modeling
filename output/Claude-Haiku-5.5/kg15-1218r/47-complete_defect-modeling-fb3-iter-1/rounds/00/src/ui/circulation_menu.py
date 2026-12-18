"""Circulation management menu (administrator)."""

from services.borrow_service import borrow_service
from ui.console import pause, print_header, print_table, prompt_text
from ui.menu import MenuItem, run_menu
from utils.validators import validator


def run_circulation_menu():
    items = [
        MenuItem("List active loans (with overdue status)", _list_loans, "l", admin_only=True),
        MenuItem("Borrow a book for a user", _borrow_for_user, "b", admin_only=True),
        MenuItem("Return a book for a user", _return_for_user, "t", admin_only=True),
        MenuItem("List pending reservations", _list_reservations, "p", admin_only=True),
    ]
    run_menu("CIRCULATION MANAGEMENT", items, back_label="Back to previous menu")


def _list_loans():
    loans = borrow_service.get_active_loans()
    print_header(f"ACTIVE LOANS ({len(loans)})")
    rows = []
    for loan in loans:
        status = f"OVERDUE by {loan['overdue_days']} day(s)" if loan["overdue_days"] > 0 else "On time"
        rows.append([loan["StudentId"], loan["Name"], loan["BookId"], loan["BookName"],
                     loan["BorrowTime"], status])
    print_table(["Student ID", "Name", "Book ID", "Title", "Borrowed on", "Status"], rows)
    pause()


def _borrow_for_user():
    student_id = prompt_text("Student ID", validate=validator.validate_student_id, max_length=20)
    book_id = prompt_text("Book ID", validate=validator.validate_book_id)
    ok, message = borrow_service.borrow_book(student_id, book_id)
    print(message)


def _return_for_user():
    student_id = prompt_text("Student ID", validate=validator.validate_student_id, max_length=20)
    book_id = prompt_text("Book ID", validate=validator.validate_book_id)
    ok, message = borrow_service.return_book(student_id, book_id)
    print(message)


def _list_reservations():
    reservations = borrow_service.get_pending_reservations()
    print_header(f"PENDING RESERVATIONS ({len(reservations)})")
    rows = [
        [r["BookId"], r["BookName"], r["BookingState"], r["StudentId"], r["Name"], r["BorrowTime"]]
        for r in reservations
    ]
    print_table(["Book ID", "Title", "Queue", "Student ID", "Name", "Reserved on"], rows)
    pause()
