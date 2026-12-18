"""Regular user menu: borrow, return, reserve, cancel, query and history."""
from cli import views
from cli.console import pause, print_header, read_valid, report
from cli.menu import Menu
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from utils.validators import validator


class UserMenu:
    def __init__(self):
        self.menu = Menu("USER MENU", [
            ("w", "Borrow a book", self.borrow),
            ("e", "Return a book", self.return_book),
            ("v", "Reserve a book (out of stock)", self.reserve),
            ("c", "Cancel a reservation", self.cancel_reservation),
            ("s", "Search books", views.search_books_interactive),
            ("t", "Book status & circulation", views.book_status_interactive),
            ("m", "My circulation history", self.my_history),
        ])

    def run(self):
        if auth_service.current_user is None:
            print("  Please log in first.")
            return
        self.menu.run()

    @staticmethod
    def _student_id():
        return auth_service.current_user["StudentId"]

    def borrow(self):
        print_header("BORROW BOOK")
        book_id = read_valid("Book ID", validator.validate_book_id)
        if book_id is None:
            return
        ok, message = borrow_service.borrow_book(self._student_id(), book_id)
        report(ok, message)
        pause()

    def return_book(self):
        print_header("RETURN BOOK")
        book_id = read_valid("Book ID", validator.validate_book_id)
        if book_id is None:
            return
        ok, message = borrow_service.return_book(self._student_id(), book_id)
        report(ok, message)
        pause()

    def reserve(self):
        print_header("RESERVE BOOK")
        book_id = read_valid("Book ID", validator.validate_book_id)
        if book_id is None:
            return
        ok, message = borrow_service.reserve_book(self._student_id(), book_id)
        report(ok, message)
        pause()

    def cancel_reservation(self):
        print_header("CANCEL RESERVATION")
        book_id = read_valid("Book ID", validator.validate_book_id)
        if book_id is None:
            return
        ok, message = borrow_service.cancel_reservation(self._student_id(), book_id)
        report(ok, message)
        pause()

    def my_history(self):
        print_header("MY CIRCULATION HISTORY")
        views.print_history(self._student_id())
        pause()
