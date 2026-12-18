"""Administrator view of circulation: active loans, reservation queue and overdue items."""
from cli.console import pause, print_header, print_table
from cli.menu import Menu, MenuItem
from services.borrow_service import borrow_service

LOAN_COLUMNS = [("StudentId", "Student ID"), ("Name", "Name"), ("BookId", "Book ID"),
                ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("DueDate", "Due"),
                ("Overdue", "Overdue")]
QUEUE_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("BookingState", "Queue No."),
                 ("StudentId", "Student ID"), ("Name", "Name")]


class CirculationMenu:
    def __init__(self) -> None:
        self.menu = Menu(
            "CIRCULATION MANAGEMENT",
            [
                MenuItem("1", "Active loans", self._loans, "l"),
                MenuItem("2", "Reservation queues", self._queues, "q"),
                MenuItem("3", "Overdue loans", self._overdue, "o"),
            ],
            help_topic="circulation",
            admin_only=True,
        )

    def run(self) -> None:
        self.menu.run()

    def _loans(self) -> None:
        print_header("ACTIVE LOANS")
        print_table(borrow_service.list_active_loans(), LOAN_COLUMNS)
        pause()

    def _queues(self) -> None:
        print_header("RESERVATION QUEUES")
        print_table(borrow_service.list_reservations(), QUEUE_COLUMNS)
        pause()

    def _overdue(self) -> None:
        print_header("OVERDUE LOANS")
        print_table(borrow_service.list_overdue_loans(), LOAN_COLUMNS)
        pause()
