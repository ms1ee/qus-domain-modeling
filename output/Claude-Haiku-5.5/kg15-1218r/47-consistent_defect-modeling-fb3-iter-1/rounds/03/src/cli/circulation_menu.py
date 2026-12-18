"""Level-2 menu: administrator circulation management."""
from cli.common import ask_valid, pause, print_result, print_rows, print_title, require_role
from cli.book_view import LOAN_COLUMNS
from cli.menu import Menu, MenuOption
from services.borrow_service import borrow_service
from services.statistics_service import statistics_service
from utils.validators import validator

RESERVATION_LIST_COLUMNS = [
    ("BookId", "Book ID", 14),
    ("BookName", "Title", 22),
    ("StudentId", "Student ID", 14),
    ("Name", "Name", 14),
    ("QueueNumber", "Queue #", 8),
]

LOAN_LIST_COLUMNS = [
    ("StudentId", "Student ID", 14),
    ("Name", "Name", 14),
] + LOAN_COLUMNS

FREQUENCY_COLUMNS = [
    ("BookId", "Book ID", 14),
    ("BookName", "Title", 30),
    ("Times", "Times", 8),
]


class CirculationMenu:
    """Process loans and returns for any student and review circulation data."""

    def run(self) -> None:
        if not require_role(admin=True):
            return
        Menu("CIRCULATION MANAGEMENT", [
            MenuOption("Borrow on behalf of a student", self.borrow, "o"),
            MenuOption("Return on behalf of a student", self.return_book, "r"),
            MenuOption("List active loans", self.active_loans, "l"),
            MenuOption("List overdue loans", self.overdue_loans, "v"),
            MenuOption("List reservation queues", self.reservations, "n"),
            MenuOption("Circulation frequency ranking", self.frequency, "f"),
        ]).run()

    def borrow(self) -> None:
        sid = ask_valid("Student ID: ", validator.validate_student_id)
        book_id = ask_valid("Book ID: ", validator.validate_book_id)
        ok, message = borrow_service.borrow_book(sid, book_id)
        print_result(ok, message)
        pause()

    def return_book(self) -> None:
        sid = ask_valid("Student ID: ", validator.validate_student_id)
        book_id = ask_valid("Book ID: ", validator.validate_book_id)
        ok, message = borrow_service.return_book(sid, book_id)
        print_result(ok, message)
        pause()

    def active_loans(self) -> None:
        print_title("ACTIVE LOANS")
        print_rows(borrow_service.get_active_loans(), LOAN_LIST_COLUMNS)
        pause()

    def overdue_loans(self) -> None:
        print_title("OVERDUE LOANS")
        print_rows(borrow_service.get_overdue_loans(), LOAN_LIST_COLUMNS)
        pause()

    def reservations(self) -> None:
        print_title("RESERVATION QUEUES")
        print_rows(borrow_service.get_reservations(), RESERVATION_LIST_COLUMNS)
        pause()

    def frequency(self) -> None:
        print_title("CIRCULATION FREQUENCY (most circulated first)")
        print_rows(statistics_service.get_circulation_frequency(), FREQUENCY_COLUMNS)
        pause()
