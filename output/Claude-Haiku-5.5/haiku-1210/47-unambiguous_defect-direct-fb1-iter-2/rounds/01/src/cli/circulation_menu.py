"""Circulation management (administrator): loans, on-behalf operations and user records."""
from cli.console import Menu, MenuItem, ask, print_table, report, require_admin, section, error, info
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.validators import validator

LOAN_COLUMNS = [
    ("StudentId", "Student ID"),
    ("BookId", "Book ID"),
    ("BookName", "Title"),
    ("BorrowTime", "Borrowed"),
    ("DueDate", "Due date"),
    ("Overdue", "Overdue"),
]
ACTIVE_COLUMNS = [
    ("BookId", "Book ID"),
    ("BookName", "Title"),
    ("BorrowTime", "Borrowed"),
    ("DueDate", "Due date"),
    ("Overdue", "Overdue"),
]
RESERVATION_COLUMNS = [
    ("BookId", "Book ID"),
    ("BookName", "Title"),
    ("QueuePosition", "Queue #"),
    ("BorrowTime", "Requested"),
]
HISTORY_COLUMNS = [
    ("BookId", "Book ID"),
    ("BookName", "Title"),
    ("BorrowTime", "Borrowed"),
    ("ReturnTime", "Returned"),
]


def show_user_circulation(student_id):
    """Display a user's active loans, reservations and history in separate sections."""
    data = borrow_service.get_user_circulation(student_id)
    section(f"Currently borrowed ({len(data['active'])})")
    print_table(data["active"], ACTIVE_COLUMNS)
    section(f"Reservations ({len(data['reservations'])})")
    print_table(data["reservations"], RESERVATION_COLUMNS)
    section(f"Past records ({len(data['history'])})")
    print_table(data["history"], HISTORY_COLUMNS)


def _list_loans():
    loans = borrow_service.list_active_loans()
    overdue = sum(1 for loan in loans if loan["Overdue"] == "Yes")
    section(f"Active loans: {len(loans)} (overdue: {overdue})")
    print_table(loans, LOAN_COLUMNS)


def _borrow_for():
    student_id = ask("Student ID", validator.validate_student_id)
    book_id = ask("Book ID", validator.validate_book_id)
    report(*borrow_service.borrow_book(student_id, book_id))


def _return_for():
    student_id = ask("Student ID", validator.validate_student_id)
    book_id = ask("Book ID", validator.validate_book_id)
    report(*borrow_service.return_book(student_id, book_id))


def _reserve_for():
    student_id = ask("Student ID", validator.validate_student_id)
    book_id = ask("Book ID", validator.validate_book_id)
    report(*borrow_service.reserve_book(student_id, book_id))


def _view_user():
    student_id = ask("Student ID", validator.validate_student_id)
    if user_service.get_user_by_id(student_id) is None:
        error("User not found.")
        return
    show_user_circulation(student_id)


def run_circulation_management():
    if not require_admin():
        return
    Menu(
        "CIRCULATION MANAGEMENT",
        [
            MenuItem("1", "l", "List active loans", _list_loans),
            MenuItem("2", "b", "Borrow on behalf of a user", _borrow_for),
            MenuItem("3", "r", "Return on behalf of a user", _return_for),
            MenuItem("4", "v", "Reserve on behalf of a user", _reserve_for),
            MenuItem("5", "u", "View a user's circulation records", _view_user),
        ],
    ).run()
    info("Returned from circulation management.")
