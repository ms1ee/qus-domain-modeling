"""Regular user menu: borrow, return, reserve and query. Administrators can also use it."""
from services.auth_service import auth_service
from services.borrow_service import borrow_service, due_date_of, is_overdue
from ui.book_menu import prompt_book_id, search_books_interactive, show_book_status
from ui.console import print_error, print_info, print_success, print_table, print_title, show_result
from ui.menu import Menu, MenuItem

USER_MENU_HELP = (
    "Regular user menu\n"
    "  Borrow (a): enter a Book ID; limited to 5 books at a time, 30-day loan period.\n"
    "  Return (t): return a book you borrowed; stock is restored automatically.\n"
    "  Reserve (v): queue for a book that is out of stock; you receive a queue number.\n"
    "  Cancel reservation (c): leave the reservation queue.\n"
    "  My records (m): current loans (with overdue status), reservations and history.\n"
    "  Search (s) and Book status (d): look up books and their circulation status.\n"
)


class UserMenu:
    """Operations available to a logged-in user. Pass allow_logout=False when nested in another menu."""

    def __init__(self, allow_logout: bool = True):
        items = [
            MenuItem("Borrow a book", self.borrow, "a"),
            MenuItem("Return a book", self.return_book, "t"),
            MenuItem("Reserve a book", self.reserve, "v"),
            MenuItem("Cancel a reservation", self.cancel_reservation, "c"),
            MenuItem("My circulation records", self.my_records, "m"),
            MenuItem("Search books", search_books_interactive, "s"),
            MenuItem("Book status", show_book_status, "d"),
        ]
        if allow_logout:
            items.append(MenuItem("Logout", self.logout, "o"))
        self.menu = Menu("Regular User Menu", items, help_text=USER_MENU_HELP)

    def run(self):
        if not auth_service.is_logged_in():
            print_error("Please log in first.")
            return
        self.menu.run()

    def _student_id(self) -> str:
        return auth_service.current_user.studentId

    def logout(self):
        auth_service.logout()
        print_success("You have been logged out.")
        return True

    def borrow(self):
        book_id = prompt_book_id("Book ID to borrow (b to cancel): ")
        if book_id is None:
            return
        ok, message = borrow_service.borrow_book(self._student_id(), book_id)
        show_result(ok, message)

    def return_book(self):
        book_id = prompt_book_id("Book ID to return (b to cancel): ")
        if book_id is None:
            return
        ok, message = borrow_service.return_book(self._student_id(), book_id)
        show_result(ok, message)

    def reserve(self):
        book_id = prompt_book_id("Book ID to reserve (b to cancel): ")
        if book_id is None:
            return
        ok, message = borrow_service.reserve_book(self._student_id(), book_id)
        show_result(ok, message)

    def cancel_reservation(self):
        book_id = prompt_book_id("Book ID of the reservation to cancel (b to cancel): ")
        if book_id is None:
            return
        ok, message = borrow_service.cancel_reservation(self._student_id(), book_id)
        show_result(ok, message)

    def my_records(self):
        records = borrow_service.get_user_records(self._student_id())
        if records is None:
            print_error("Unable to load your records right now.")
            return
        print_title("My Circulation Records")
        print_info("Currently borrowed:")
        print_table(
            ["Book ID", "Title", "Borrowed", "Due date", "Status"],
            [
                [r.bookId, r.bookName, r.borrowTime, due_date_of(r.borrowTime),
                 "OVERDUE" if is_overdue(r.borrowTime) else "On loan"]
                for r in records["borrowed"]
            ],
        )
        print_info("\nReservations:")
        print_table(
            ["Queue no.", "Book ID", "Title", "Reserved on"],
            [[r.bookingState, r.bookId, r.bookName, r.createTime] for r in records["reservations"]],
        )
        print_info("\nPast returns:")
        print_table(
            ["Book ID", "Title", "Borrowed", "Returned"],
            [[r.bookId, r.bookName, r.borrowTime, r.returnTime] for r in records["history"]],
        )
