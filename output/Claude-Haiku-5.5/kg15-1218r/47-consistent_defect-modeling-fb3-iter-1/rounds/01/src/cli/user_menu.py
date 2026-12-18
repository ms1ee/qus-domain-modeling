"""Regular user menu: borrow, return, reserve and query."""
from cli.book_view import (HISTORY_COLUMNS, LOAN_COLUMNS, RESERVATION_COLUMNS,
                           print_book_status, search_books_interactive)
from cli.common import ask_valid, pause, print_result, print_rows, print_title, require_role
from cli.menu import Menu, MenuOption
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from utils.validators import validator


class UserMenu:
    """Menu for regular users. Administrators can open it as 'regular user functions'."""

    def __init__(self, embedded: bool = False):
        self.embedded = embedded

    def _build(self) -> Menu:
        user = auth_service.current_user
        title = f"USER MENU - {user.name} ({user.student_id})" if user else "USER MENU"
        return Menu(
            title,
            [
                MenuOption("Borrow a book", self.borrow, "o"),
                MenuOption("Return a book", self.return_book, "r"),
                MenuOption("Reserve a book", self.reserve, "v"),
                MenuOption("Cancel a reservation", self.cancel_reservation, "n"),
                MenuOption("Search books", search_books_interactive, "s"),
                MenuOption("Book status", self.book_status, "t"),
                MenuOption("My circulation history", self.history, "h"),
            ],
            back_label="Back to administrator menu" if self.embedded else "Logout",
        )

    def run(self) -> None:
        if not require_role():
            return
        self._build().run()

    def _student_id(self) -> str:
        """Regular users always act on their own account; administrators may name another student."""
        user = auth_service.current_user
        if not user.is_admin_user:
            return user.student_id
        entered = ask_valid(f"Student ID [{user.student_id}]: ", validator.validate_student_id, optional=True)
        return entered or user.student_id

    def borrow(self) -> None:
        sid = self._student_id()
        book_id = ask_valid("Book ID: ", validator.validate_book_id)
        ok, message = borrow_service.borrow_book(sid, book_id)
        print_result(ok, message)
        pause()

    def return_book(self) -> None:
        sid = self._student_id()
        book_id = ask_valid("Book ID: ", validator.validate_book_id)
        ok, message = borrow_service.return_book(sid, book_id)
        print_result(ok, message)
        pause()

    def reserve(self) -> None:
        sid = self._student_id()
        book_id = ask_valid("Book ID: ", validator.validate_book_id)
        ok, message = borrow_service.reserve_book(sid, book_id)
        print_result(ok, message)
        pause()

    def cancel_reservation(self) -> None:
        sid = self._student_id()
        book_id = ask_valid("Book ID: ", validator.validate_book_id)
        ok, message = borrow_service.cancel_reservation(sid, book_id)
        print_result(ok, message)
        pause()

    def book_status(self) -> None:
        book_id = ask_valid("Book ID: ", validator.validate_book_id)
        status = book_service.get_book_status(book_id)
        if status is None:
            print_result(False, "Book not found.")
            pause()
            return
        is_admin = auth_service.current_user.is_admin_user
        print_book_status(status, show_borrowers=is_admin)
        pause()

    def history(self) -> None:
        sid = self._student_id()
        data = borrow_service.get_user_history(sid)
        print_title(f"CIRCULATION HISTORY - {sid}")
        print("\nCurrently borrowed:")
        print_rows(data["current"], LOAN_COLUMNS)
        print("\nReservations:")
        print_rows(data["reservations"], RESERVATION_COLUMNS)
        print("\nReturned records:")
        print_rows(data["returned"], HISTORY_COLUMNS)
        pause()
