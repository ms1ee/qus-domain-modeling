"""Regular user menu and the shared user-registration flow."""
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from ui.book_views import search_books_interactive, show_book_detail
from ui.console import (Menu, MenuItem, ask_validated, print_message, print_section,
                        print_table, wait_for_enter)
from utils.validators import validator


def _current_id():
    return auth_service.current_user["StudentId"]


def register_user_interactive():
    """Interactive registration form (used by guests and administrators)."""
    from ui.console import print_banner
    print_banner("USER REGISTRATION")
    sid = ask_validated("Student ID (letters/digits, max 20)", validator.validate_student_id)
    if sid is None:
        return
    name = ask_validated("Name (1-20 characters)", validator.validate_name)
    if name is None:
        return
    password = ask_validated("Password (cannot be empty)", validator.validate_password)
    if password is None:
        return
    tel = ask_validated("Contact (phone or email)", validator.validate_tel, optional=True)
    if tel is None:
        return
    ok, msg = user_service.register_user(sid, name, password, tel or None)
    print_message(ok, msg)
    wait_for_enter()


class UserMenu:
    """Functions available to every logged-in account."""

    def __init__(self):
        name = auth_service.current_user["Name"] if auth_service.current_user else "User"
        self.menu = Menu(
            f"USER MENU - {name}",
            [
                MenuItem("Borrow book", self.borrow, "b"),
                MenuItem("Return book", self.return_book, "r"),
                MenuItem("Reserve book (out of stock)", self.reserve, "e"),
                MenuItem("My circulation records", self.my_records, "m"),
                MenuItem("Search books", search_books_interactive, "s"),
                MenuItem("Book details", show_book_detail, "d"),
            ],
            back_label="Back to main menu",
        )

    def run(self):
        return self.menu.run()

    def _ask_book(self):
        return ask_validated("Book ID", validator.validate_book_id)

    def borrow(self):
        bid = self._ask_book()
        if bid is None:
            return None
        ok, msg = borrow_service.borrow_book(_current_id(), bid)
        print_message(ok, msg)
        wait_for_enter()
        return None

    def return_book(self):
        bid = self._ask_book()
        if bid is None:
            return None
        ok, msg = borrow_service.return_book(_current_id(), bid)
        print_message(ok, msg)
        wait_for_enter()
        return None

    def reserve(self):
        bid = self._ask_book()
        if bid is None:
            return None
        ok, msg = borrow_service.reserve_book(_current_id(), bid)
        print_message(ok, msg)
        wait_for_enter()
        return None

    def my_records(self):
        data = borrow_service.get_circulation_for_user(_current_id())
        if data is None:
            print_message(False, "Could not load your records. Please try again later.")
            wait_for_enter()
            return None
        print_section(f"Currently borrowed ({len(data['borrowed'])})")
        print_table(data["borrowed"], ["BookId", "BookName", "BorrowTime", "DueDate", "Status"],
                    ["Book ID", "Title", "Borrowed On", "Due Date", "Status"])
        print_section(f"Reservations ({len(data['reserved'])})")
        print_table(data["reserved"], ["QueuePosition", "BookId", "BookName"],
                    ["Queue #", "Book ID", "Title"])
        print_section(f"History - returned ({len(data['history'])})")
        print_table(data["history"], ["BookId", "BookName", "BorrowTime", "ReturnTime"],
                    ["Book ID", "Title", "Borrowed On", "Returned On"])
        wait_for_enter()
        return None
