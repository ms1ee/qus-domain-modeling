"""Administrator circulation management: loans, reservations, overdue items and returns."""
from cli.console import Menu, ask_valid, banner, pause, print_table, show_result
from services.borrow_service import borrow_service
from utils.validators import validator


def _loan_rows(loans):
    return [[r["StudentId"], r["BookId"], r.get("BookName") or "-", r["BorrowTime"],
             r["due_date"], "OVERDUE" if r["overdue"] else "on time"] for r in loans]


def active_loans_flow():
    banner("ACTIVE LOANS")
    print_table(["Student ID", "Book ID", "Title", "Borrow Date", "Due Date", "Status"],
                _loan_rows(borrow_service.get_active_loans()))
    pause()


def overdue_loans_flow():
    banner("OVERDUE LOANS")
    print_table(["Student ID", "Book ID", "Title", "Borrow Date", "Due Date", "Status"],
                _loan_rows(borrow_service.get_overdue_loans()))
    pause()


def reservations_flow():
    banner("RESERVATION QUEUES")
    print_table(["Book ID", "Title", "Queue Position", "Student ID"],
                [[r["BookId"], r.get("BookName") or "-", r["BookingState"], r["StudentId"]]
                 for r in borrow_service.get_reservations()])
    pause()


def return_on_behalf_flow():
    banner("RETURN ON BEHALF OF A USER")
    student_id = ask_valid("Student ID: ", validator.validate_student_id)
    if student_id is None:
        return
    book_id = ask_valid("Book ID: ", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.return_book(student_id, book_id)
    show_result(ok, message)
    pause()


def circulation_menu():
    menu = Menu(
        "CIRCULATION MANAGEMENT",
        [
            ("l", "View active loans", active_loans_flow),
            ("o", "View overdue loans", overdue_loans_flow),
            ("q", "View reservation queues", reservations_flow),
            ("r", "Return a book on behalf of a user", return_on_behalf_flow),
        ],
        help_topic="admin",
    )
    return menu.run()
