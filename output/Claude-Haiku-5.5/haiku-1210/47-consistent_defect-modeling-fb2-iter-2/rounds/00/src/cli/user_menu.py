"""Regular user menu: borrow, return, reserve, records, search and status."""
import datetime as dt

from cli.book_views import search_books_interactive, show_book_status
from cli.console import ask_field, pause, print_error, print_header, print_info, print_table, report
from cli.help_menu import show_help
from cli.menu import Menu, MenuItem
from config.settings import LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from utils.validators import validator

LOAN_RECORD_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("DueDate", "Due date")]
RESERVATION_RECORD_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("BookingState", "Queue #"), ("CreateTime", "Reserved at")]
HISTORY_RECORD_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("ReturnTime", "Returned")]


class UserMenu:
    def __init__(self, exit_label="Logout"):
        self.menu = Menu(
            "USER MENU",
            [
                MenuItem("1", "b", "Borrow a book", self.borrow),
                MenuItem("2", "u", "Return a book", self.return_book),
                MenuItem("3", "v", "Reserve an unavailable book", self.reserve),
                MenuItem("4", "c", "Cancel a reservation", self.cancel_reservation),
                MenuItem("5", "m", "My circulation records", self.my_records),
                MenuItem("6", "s", "Search books", search_books_interactive),
                MenuItem("7", "i", "Book status and circulation", show_book_status),
                MenuItem("8", "h", "Help", show_help),
            ],
            exit_label=exit_label,
            exit_shortcut="x",
        )

    def run(self):
        self.menu.run()

    def _identify(self):
        """Ask for the student ID. Regular users may only act on their own account."""
        current = auth_service.current_user
        if current is None:
            print_error("You must log in first.")
            return None
        sid = ask_field("Student ID (/back to cancel)", validator.validate_student_id)
        if sid is None:
            return None
        if not current.is_admin and sid != current.student_id:
            print_error("Regular users may only operate on their own account.")
            pause()
            return None
        return sid

    def _book_id(self):
        return ask_field("Book ID (/back to cancel)", validator.validate_book_id)

    def borrow(self):
        print_header("Borrow a Book")
        sid = self._identify()
        if sid is None:
            return
        bid = self._book_id()
        if bid is None:
            return
        ok, message = borrow_service.borrow_book(sid, bid)
        report(ok, message)
        pause()

    def return_book(self):
        print_header("Return a Book")
        sid = self._identify()
        if sid is None:
            return
        bid = self._book_id()
        if bid is None:
            return
        ok, message = borrow_service.return_book(sid, bid)
        report(ok, message)
        pause()

    def reserve(self):
        print_header("Reserve a Book")
        print_info("Reservations are accepted only when no copy is free for you.")
        sid = self._identify()
        if sid is None:
            return
        bid = self._book_id()
        if bid is None:
            return
        ok, message = borrow_service.reserve_book(sid, bid)
        report(ok, message)
        pause()

    def cancel_reservation(self):
        print_header("Cancel a Reservation")
        sid = self._identify()
        if sid is None:
            return
        bid = self._book_id()
        if bid is None:
            return
        ok, message = borrow_service.cancel_reservation(sid, bid)
        report(ok, message)
        pause()

    def my_records(self):
        print_header("Circulation Records")
        sid = self._identify()
        if sid is None:
            return
        records = borrow_service.get_user_records(sid)
        if records is None:
            print_error("Records could not be loaded. Please try again.")
            pause()
            return
        print(f"\n  [Currently borrowed] ({len(records['borrowed'])})")
        print_table(records["borrowed"], LOAN_RECORD_COLUMNS)
        print(f"\n  [Reservations] ({len(records['reservations'])})")
        print_table(records["reservations"], RESERVATION_RECORD_COLUMNS)
        print(f"\n  [History - returned] ({len(records['history'])})")
        print_table(records["history"], HISTORY_RECORD_COLUMNS)
        pause()
