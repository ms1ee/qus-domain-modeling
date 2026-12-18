"""Regular user menu: borrow, return, reserve, records, search, status, password."""
from cli.book_search import search_books_interactive, show_book_status
from cli.console import ask, confirm, pause, print_header, print_table, read_secret
from cli.menu import Menu, MenuItem
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.validators import validator


class UserMenu:
    def __init__(self) -> None:
        self.menu = Menu(
            "USER MENU",
            [
                MenuItem("1", "Borrow a book", self._borrow, "b"),
                MenuItem("2", "Return a book", self._return, "r"),
                MenuItem("3", "Reserve an unavailable book", self._reserve, "v"),
                MenuItem("4", "My borrowing records", self._records, "m"),
                MenuItem("5", "Search books", search_books_interactive, "s"),
                MenuItem("6", "Book status", self._status, "t"),
                MenuItem("7", "Change my password", self._change_password, "p"),
            ],
            help_topic="user",
            back_label="Logout / back",
            login_required=True,
        )

    def run(self) -> None:
        self.menu.run()

    @staticmethod
    def _student_id() -> str:
        return auth_service.current_student_id() or ""

    def _ask_book_id(self):
        return ask("Book ID", validator.validate_book_id)

    def _borrow(self) -> None:
        print_header("BORROW A BOOK")
        book_id = self._ask_book_id()
        if book_id is None:
            return
        _, message = borrow_service.borrow_book(self._student_id(), book_id)[0], \
            borrow_service.borrow_book.__self__ and None
        ok, message = self._do_borrow(book_id)
        print(("SUCCESS: " if ok else "FAILED: ") + message)
        pause()

    def _do_borrow(self, book_id):
        return borrow_service.borrow_book(self._student_id(), book_id)

    def _return(self) -> None:
        print_header("RETURN A BOOK")
        book_id = self._ask_book_id()
        if book_id is None:
            return
        ok, message = borrow_service.return_book(self._student_id(), book_id)
        print(("SUCCESS: " if ok else "FAILED: ") + message)
        pause()

    def _reserve(self) -> None:
        print_header("RESERVE A BOOK")
        book_id = self._ask_book_id()
        if book_id is None:
            return
        ok, message = borrow_service.reserve_book(self._student_id(), book_id)
        print(("SUCCESS: " if ok else "FAILED: ") + message)
        pause()

    def _records(self) -> None:
        print_header("MY BORROWING RECORDS")
        records = borrow_service.get_user_records(self._student_id())
        columns_active = [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
                          ("DueDate", "Due date"), ("Overdue", "Overdue")]
        columns_reserve = [("BookId", "Book ID"), ("BookName", "Title"), ("BookingState", "Queue No.")]
        columns_history = [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
                           ("ReturnTime", "Returned")]
        print("\n  Currently borrowed:")
        print_table(records["borrowed"], columns_active)
        print("\n  Reservations:")
        print_table(records["reservations"], columns_reserve)
        print("\n  History (returned):")
        print_table(records["history"], columns_history)
        pause()

    def _status(self) -> None:
        print_header("BOOK STATUS")
        book_id = self._ask_book_id()
        if book_id is None:
            return
        show_book_status(book_id)

    def _change_password(self) -> None:
        print_header("CHANGE PASSWORD")
        old = ask("Current password", None, secret=True)
        if old is None:
            return
        new = ask("New password (6-20 characters)", validator.validate_password, secret=True)
        if new is None:
            return
        repeat = read_secret("Confirm new password: ").strip()
        if repeat != new:
            print("FAILED: passwords do not match.")
            pause()
            return
        if not confirm("Change your password?"):
            print("Password change cancelled.")
            pause()
            return
        ok, message = user_service.change_own_password(self._student_id(), old, new)
        print(("SUCCESS: " if ok else "FAILED: ") + message)
        pause()
