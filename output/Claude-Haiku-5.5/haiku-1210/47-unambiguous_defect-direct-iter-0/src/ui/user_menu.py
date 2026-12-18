"""Regular user menu: borrow, return, reserve and query."""
from services.auth_service import auth_service
from ui import circulation_ui
from ui.console import logged_in_only, print_error, pause
from ui.menu import Menu, MenuOption


class UserMenu:
    """Functions available to regular users (also used by administrators for their own account)."""

    def __init__(self):
        self.menu = Menu(
            "USER MENU",
            [
                MenuOption("1", "o", "Borrow a book", self.borrow),
                MenuOption("2", "i", "Return a book", self.return_book),
                MenuOption("3", "r", "Reserve an out-of-stock book", self.reserve),
                MenuOption("4", "c", "Cancel a reservation", self.cancel_reservation),
                MenuOption("5", "m", "My borrowing history", self.my_records),
                MenuOption("6", "s", "Search books", self.search),
                MenuOption("7", "d", "Book status / details", self.book_status),
            ],
        )

    def run(self):
        if not auth_service.is_logged_in():
            print_error("You must be logged in to use the user menu.")
            pause()
            return
        self.menu.run()

    @staticmethod
    def _sid():
        return auth_service.current_user["StudentId"]

    @logged_in_only
    def borrow(self):
        circulation_ui.borrow_flow(self._sid())

    @logged_in_only
    def return_book(self):
        circulation_ui.return_flow(self._sid())

    @logged_in_only
    def reserve(self):
        circulation_ui.reserve_flow(self._sid())

    @logged_in_only
    def cancel_reservation(self):
        circulation_ui.cancel_reservation_flow(self._sid())

    @logged_in_only
    def my_records(self):
        circulation_ui.records_flow(self._sid())

    @logged_in_only
    def search(self):
        circulation_ui.search_flow()

    @logged_in_only
    def book_status(self):
        circulation_ui.status_flow()
