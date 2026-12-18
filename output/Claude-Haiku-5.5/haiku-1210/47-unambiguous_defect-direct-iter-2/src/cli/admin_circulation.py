"""Administrator circulation management menu."""
from cli.console import Menu, pause, print_header, print_table, prompt_valid, show_result
from services.borrow_service import borrow_service
from utils.validators import validator

LOAN_COLUMNS = [
    ("BookId", "Book ID"),
    ("BookName", "Title"),
    ("StudentId", "Student ID"),
    ("Name", "Borrower"),
    ("BorrowTime", "Borrowed"),
    ("DueDate", "Due"),
    ("Overdue", "Overdue"),
]

QUEUE_COLUMNS = [
    ("BookId", "Book ID"),
    ("BookName", "Title"),
    ("QueuePosition", "Queue no."),
    ("StudentId", "Student ID"),
    ("Name", "Name"),
]


def handle_active_loans():
    print_header("Active loans")
    print_table(borrow_service.list_active_loans(), LOAN_COLUMNS)
    pause()
    return None


def handle_overdue_loans():
    print_header("Overdue loans")
    print_table(borrow_service.list_overdue_loans(), LOAN_COLUMNS)
    pause()
    return None


def handle_reservation_queue():
    print_header("Reservation queue")
    print_table(borrow_service.list_reservations(), QUEUE_COLUMNS)
    pause()
    return None


def _ask_ids():
    sid = prompt_valid("Student ID", validator.validate_student_id)
    if sid is None:
        return None, None
    bid = prompt_valid("Book ID", validator.validate_book_id)
    if bid is None:
        return None, None
    return sid, bid


def handle_borrow_for_user():
    sid, bid = _ask_ids()
    if sid is None:
        return None
    ok, message = borrow_service.borrow_book(sid, bid)
    show_result(ok, message)
    return None


def handle_return_for_user():
    sid, bid = _ask_ids()
    if sid is None:
        return None
    ok, message = borrow_service.return_book(sid, bid)
    show_result(ok, message)
    return None


def handle_reserve_for_user():
    sid, bid = _ask_ids()
    if sid is None:
        return None
    ok, message = borrow_service.reserve_book(sid, bid)
    show_result(ok, message)
    return None


def build_circulation_menu():
    return Menu(
        "CIRCULATION MANAGEMENT",
        [
            ("1", "l", "Active loans", handle_active_loans),
            ("2", "o", "Overdue loans", handle_overdue_loans),
            ("3", "q", "Reservation queue", handle_reservation_queue),
            ("4", "b", "Borrow a book for a user", handle_borrow_for_user),
            ("5", "r", "Return a book for a user", handle_return_for_user),
            ("6", "v", "Reserve a book for a user", handle_reserve_for_user),
        ],
        role="admin",
    )
