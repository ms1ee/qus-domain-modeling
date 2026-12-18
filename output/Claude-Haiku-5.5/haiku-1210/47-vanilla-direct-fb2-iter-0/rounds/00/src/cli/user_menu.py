"""Regular user menus (also reachable by administrators through the administrator menu)."""
from cli.book_menu import search_books_interactive, show_book_status
from cli.console import ask_text, print_book_table, print_error, print_section, print_success, print_table
from cli.menu import Menu, MenuItem, require_login
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.circulation_service import circulation_service
from utils.validators import validator


def _report(ok, message):
    if ok:
        print_success(message)
    else:
        print_error(message)


def _current_student_id():
    return auth_service.current_user["StudentId"]


class QueryMenu:
    def __init__(self):
        self.menu = Menu("QUERY MENU", [
            MenuItem(1, "s", "Search books (multi-condition)", search_books_interactive),
            MenuItem(2, "l", "List all books", self.list_books),
            MenuItem(3, "m", "My circulation history", self.history),
            MenuItem(4, "t", "Book status (details & queue)", show_book_status),
        ], back_label="Back to user menu", help_topic="query")

    def run(self):
        if not require_login():
            return False
        return self.menu.run()

    @staticmethod
    def list_books():
        print_book_table(book_service.get_all_books())

    @staticmethod
    def history():
        if not require_login():
            return
        data = circulation_service.get_user_circulation(_current_student_id())
        print_section("Currently borrowed")
        rows = [[r["BookId"], r["BookName"], r["BorrowTime"], r["DueDate"],
                 "OVERDUE" if r["Overdue"] else "On time"] for r in data["borrowed"]]
        print_table(["Book ID", "Title", "Borrowed", "Due date", "Status"], rows)
        print_section("Reservation queue")
        rows = [[r["BookId"], r["BookName"], r["BookingState"], r["BorrowTime"]] for r in data["reserved"]]
        print_table(["Book ID", "Title", "Queue #", "Requested"], rows)
        print_section("Past records (returned)")
        rows = [[r["BookId"], r["BookName"], r["BorrowTime"], r["ReturnTime"]] for r in data["history"]]
        print_table(["Book ID", "Title", "Borrowed", "Returned"], rows)


class UserMenu:
    def __init__(self, back_label="Back to main menu"):
        self.query_menu = QueryMenu()
        self.menu = Menu("USER MENU", [
            MenuItem(1, "b", "Borrow a book", self.borrow),
            MenuItem(2, "r", "Return a book", self.return_book),
            MenuItem(3, "v", "Reserve a book (join queue)", self.reserve),
            MenuItem(4, "c", "Cancel a reservation", self.cancel_reservation),
            MenuItem(5, "s", "Query books and records", self.query_menu.run),
            MenuItem(6, "o", "Logout", self.logout),
        ], back_label=back_label, help_topic="user")

    def run(self):
        if not require_login():
            return False
        return self.menu.run()

    def borrow(self):
        if not require_login():
            return
        book_id = ask_text("Book ID to borrow", validator.validate_book_id)
        ok, message = borrow_service.borrow_book(_current_student_id(), book_id)
        _report(ok, message)

    def return_book(self):
        if not require_login():
            return
        book_id = ask_text("Book ID to return", validator.validate_book_id)
        ok, message = borrow_service.return_book(_current_student_id(), book_id)
        _report(ok, message)

    def reserve(self):
        if not require_login():
            return
        book_id = ask_text("Book ID to reserve", validator.validate_book_id)
        ok, message = borrow_service.reserve_book(_current_student_id(), book_id)
        _report(ok, message)

    def cancel_reservation(self):
        if not require_login():
            return
        book_id = ask_text("Book ID of the reservation to cancel", validator.validate_book_id)
        ok, message = borrow_service.cancel_reservation(_current_student_id(), book_id)
        _report(ok, message)

    @staticmethod
    def logout():
        auth_service.logout()
        print_success("You have been logged out.")
        return True
