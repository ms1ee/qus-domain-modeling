"""Regular user functions: borrow, return, reserve and query (also used by admins)."""
from services.borrow_service import borrow_service
from ui.book_menu import BookMenu
from ui.console import Menu, MenuItem, ask, pause, print_table, report
from ui.help import HELP_USER
from utils.validators import validator

RECORD_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
                  ("DueDate", "Due"), ("Overdue", "Overdue")]
RESERVATION_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"),
                       ("BookingState", "Queue position")]
HISTORY_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
                   ("ReturnTime", "Returned")]


class UserFunctionsMenu:
    """Borrowing and query menu. Regular users may only act on their own student ID."""

    def __init__(self, current_user):
        self.current_user = current_user
        self.menu = Menu(f"BORROW & QUERY MENU - {current_user.name}", [
            MenuItem("1", "b", "Borrow a book", self.borrow),
            MenuItem("2", "r", "Return a book", self.return_book),
            MenuItem("3", "v", "Reserve a book (queue)", self.reserve),
            MenuItem("4", "c", "Cancel a reservation", self.cancel_reservation),
            MenuItem("5", "m", "My circulation records", self.my_records),
            MenuItem("6", "s", "Search and browse books", self.browse_books),
        ], back_label="Back", help_text=HELP_USER)

    def run(self):
        return self.menu.run()

    def _ask_student_id(self):
        sid = ask("Student ID", validator.validate_student_id)
        if sid is None:
            return None
        if not self.current_user.is_administrator and sid != self.current_user.student_id:
            print("  ! Regular users can only operate on their own student ID.")
            pause()
            return None
        return sid

    def _ask_book_id(self):
        return ask("Book ID", validator.validate_book_id)

    def borrow(self):
        sid = self._ask_student_id()
        if sid is None:
            return None
        bid = self._ask_book_id()
        if bid is None:
            return None
        report(borrow_service.borrow_book(sid, bid))
        pause()
        return None

    def return_book(self):
        sid = self._ask_student_id()
        if sid is None:
            return None
        bid = self._ask_book_id()
        if bid is None:
            return None
        report(borrow_service.return_book(sid, bid))
        pause()
        return None

    def reserve(self):
        sid = self._ask_student_id()
        if sid is None:
            return None
        bid = self._ask_book_id()
        if bid is None:
            return None
        report(borrow_service.reserve_book(sid, bid))
        pause()
        return None

    def cancel_reservation(self):
        sid = self._ask_student_id()
        if sid is None:
            return None
        bid = self._ask_book_id()
        if bid is None:
            return None
        report(borrow_service.cancel_reservation(sid, bid))
        pause()
        return None

    def my_records(self):
        sid = self._ask_student_id()
        if sid is None:
            return None
        data = borrow_service.get_user_circulation(sid)
        if data is None:
            print("  ! Could not load circulation records.")
            pause()
            return None
        print("\n  --- Currently borrowed ---")
        print_table(data["borrowed"], RECORD_COLUMNS)
        print("\n  --- Reservations ---")
        print_table(data["reservations"], RESERVATION_COLUMNS)
        print("\n  --- Returned history ---")
        print_table(data["history"], HISTORY_COLUMNS)
        pause()
        return None

    def browse_books(self):
        BookMenu(is_admin=False).run()
        return None
