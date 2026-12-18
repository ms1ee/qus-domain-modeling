"""Regular user menu: borrow, return, reserve, records, search and book status."""
from cli.book_menu import search_books_interactive
from cli.console import Menu, MenuItem, ask, print_info, print_table, show_result
from cli.help_info import HELP_TEXTS
from cli.permissions import require_login
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from utils.validators import validator


class UserMenu:
    """nested=True is used when an administrator opens regular-user functions; 'back' does not log out."""

    def __init__(self, nested=False):
        self.nested = nested
        items = [
            MenuItem("1", "b", "Borrow a book", self.borrow),
            MenuItem("2", "r", "Return a book", self.return_book),
            MenuItem("3", "v", "Reserve an out-of-stock book", self.reserve),
            MenuItem("4", "m", "My borrowing & reservation records", self.my_records),
            MenuItem("5", "s", "Search books", search_books_interactive),
            MenuItem("6", "t", "Book status & circulation", self.book_status),
            MenuItem("7", "h", "Help (functions)", lambda: print(HELP_TEXTS["functions"])),
        ]
        if nested:
            items.append(MenuItem("0", "q", "Back to administrator menu", None))
            title = "Regular User Functions"
        else:
            items.append(MenuItem("0", "q", "Logout", self.logout))
            title = "Regular User Menu"
        self.menu = Menu(title, items)

    def run(self):
        if not require_login():
            return
        self.menu.run()

    @staticmethod
    def _student_id():
        user = auth_service.current_user
        return user["StudentId"] if user else None

    def borrow(self):
        bid = ask("Book ID to borrow", validator.validate_book_id)
        if bid is None:
            return None
        show_result(borrow_service.borrow_book(self._student_id(), bid))
        return None

    def return_book(self):
        bid = ask("Book ID to return", validator.validate_book_id)
        if bid is None:
            return None
        show_result(borrow_service.return_book(self._student_id(), bid))
        return None

    def reserve(self):
        bid = ask("Book ID to reserve", validator.validate_book_id)
        if bid is None:
            return None
        show_result(borrow_service.reserve_book(self._student_id(), bid))
        return None

    def my_records(self):
        records = borrow_service.get_user_records(self._student_id())
        print("\nCurrently borrowed:")
        print_table(["Book ID", "Title", "Borrowed", "Due", "Overdue"],
                    [[r["BookId"], r["BookName"], r["BorrowTime"], r["DueDate"],
                      "YES" if r["Overdue"] else "no"] for r in records["borrowed"]])
        print("\nReservations (queue):")
        print_table(["Book ID", "Title", "Queue No."],
                    [[r["BookId"], r["BookName"], r["BookingState"]] for r in records["reserved"]])
        print("\nReturned history:")
        print_table(["Book ID", "Title", "Borrowed", "Returned"],
                    [[r["BookId"], r["BookName"], r["BorrowTime"], r["ReturnTime"]]
                     for r in records["history"]])
        print_info(f"Total: {len(records['borrowed'])} borrowed, {len(records['reserved'])} reserved, "
                   f"{len(records['history'])} returned.")
        return None

    def book_status(self):
        bid = ask("Book ID", validator.validate_book_id)
        if bid is None:
            return None
        status = borrow_service.get_book_status(bid)
        if status is None:
            print_info("No book found with that ID.")
            return None
        book = status["book"]
        print(f"Title: {book['BookName']} | Author: {book['Auth']} | Available: {status['available']} "
              f"| Stock: {book['NumStorage']} | Reserved: {book['NumBookinged']}")
        print_table(["Borrower", "Name", "Borrowed"],
                    [[l["StudentId"], l["Name"], l["BorrowTime"]] for l in status["loans"]])
        print_table(["Queue No.", "Student ID", "Name"],
                    [[r["QueueNumber"], r["StudentId"], r["Name"]] for r in status["reservations"]])
        return None

    def logout(self):
        auth_service.logout()
        print("[OK] You have logged out.")
        return True
