"""Regular user menu. Administrators can also open it for regular user functions."""
from cli.book_menu import query_book_status, run_book_search
from cli.console import Menu, current_student_id, pause, print_header, print_table, prompt_valid
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.circulation_service import circulation_service
from utils.validators import validator

USER_HELP = """
  Borrow  : enter the Book ID; you may hold up to 5 books (administrators 10).
  Return  : enter the Book ID of a book you currently borrow.
  Reserve : only for books with no free copies; you receive a queue number.
  Cancel  : removes your reservation and updates the queue.
  Records : shows borrowed books (with due dates), reservations and history.
"""

BORROW_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
                  ("DueDate", "Due date"), ("Overdue", "Overdue")]
RESERVED_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("BookingState", "Queue number")]
HISTORY_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
                   ("ReturnTime", "Returned")]


class UserMenu:
    def __init__(self):
        self.menu = Menu("Regular User Menu", [
            ("Borrow book", self.borrow, "B"),
            ("Return book", self.return_book, "R"),
            ("Reserve book (queue)", self.reserve, "V"),
            ("Cancel reservation", self.cancel_reservation, "C"),
            ("My circulation records", self.my_records, "M"),
            ("Search books", run_book_search, "S"),
            ("Book status query", query_book_status, "T"),
        ], help_text=USER_HELP)

    def run(self):
        if auth_service.current_user is None:
            print("  Please log in first.")
            pause()
            return
        self.menu.run()

    @staticmethod
    def _show_result(ok, message):
        print(f"  {message}")
        pause()

    def borrow(self):
        print_header("Borrow Book")
        book_id = prompt_valid("Book ID: ", validator.validate_book_id)
        ok, message = borrow_service.borrow_book(current_student_id(), book_id)
        self._show_result(ok, message)

    def return_book(self):
        print_header("Return Book")
        book_id = prompt_valid("Book ID: ", validator.validate_book_id)
        ok, message = borrow_service.return_book(current_student_id(), book_id)
        self._show_result(ok, message)

    def reserve(self):
        print_header("Reserve Book")
        book_id = prompt_valid("Book ID: ", validator.validate_book_id)
        ok, message = borrow_service.reserve_book(current_student_id(), book_id)
        self._show_result(ok, message)

    def cancel_reservation(self):
        print_header("Cancel Reservation")
        book_id = prompt_valid("Book ID: ", validator.validate_book_id)
        ok, message = borrow_service.cancel_reservation(current_student_id(), book_id)
        self._show_result(ok, message)

    def my_records(self):
        records = circulation_service.get_user_records(current_student_id())
        if records is None:
            print("  Unable to load your records due to a database error.")
            pause()
            return
        print_header("Currently Borrowed")
        print_table(records["borrowed"], BORROW_COLUMNS)
        print_header("Reservations")
        print_table(records["reserved"], RESERVED_COLUMNS)
        print_header("Borrowing History")
        print_table(records["history"], HISTORY_COLUMNS)
        pause()
