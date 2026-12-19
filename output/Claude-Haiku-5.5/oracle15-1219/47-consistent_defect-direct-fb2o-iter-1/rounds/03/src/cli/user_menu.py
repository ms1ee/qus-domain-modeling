"""Regular user menu: borrow, return, reserve, query and profile functions."""
from cli.display import (BOOK_LOAN_COLUMNS, BOOK_RESERVATION_COLUMNS, LOAN_COLUMNS, RESERVATION_COLUMNS,
                         RETURNED_COLUMNS, book_search_prompt, print_book_detail, print_book_table,
                         print_table)
from cli.menu_utils import Menu, MenuItem, ask_valid, pause, print_result, print_title, prompt
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.validators import validator


class UserMenu:
    def __init__(self):
        self.menu = Menu("USER MENU", [
            MenuItem("1", "b", "Borrow a book", self.borrow),
            MenuItem("2", "r", "Return a book", self.return_book),
            MenuItem("3", "v", "Reserve an out-of-stock book", self.reserve),
            MenuItem("4", "c", "Cancel a reservation", self.cancel_reservation),
            MenuItem("5", "h", "View my circulation history", self.history),
            MenuItem("6", "s", "Search books", self.search),
            MenuItem("7", "t", "Book status (details)", self.book_status),
            MenuItem("8", "p", "Update my password / contact", self.update_profile),
            MenuItem("0", "q", "Logout (back to main menu)", None, back=True),
        ])

    def run(self):
        if not auth_service.is_logged_in():
            print_result(False, "Please log in first.")
            return
        self.menu.run()

    @staticmethod
    def _student_id():
        return auth_service.current_user["StudentId"]

    def borrow(self):
        print_title("BORROW A BOOK")
        bid = ask_valid("Book ID", validator.validate_book_id)
        if bid is None:
            print("Cancelled.")
        else:
            ok, msg = borrow_service.borrow_book(self._student_id(), bid)
            print_result(ok, msg)
        pause()

    def return_book(self):
        print_title("RETURN A BOOK")
        bid = ask_valid("Book ID", validator.validate_book_id)
        if bid is None:
            print("Cancelled.")
        else:
            ok, msg = borrow_service.return_book(self._student_id(), bid)
            print_result(ok, msg)
        pause()

    def reserve(self):
        print_title("RESERVE A BOOK")
        bid = ask_valid("Book ID", validator.validate_book_id)
        if bid is None:
            print("Cancelled.")
        else:
            ok, msg = borrow_service.reserve_book(self._student_id(), bid)
            print_result(ok, msg)
        pause()

    def cancel_reservation(self):
        print_title("CANCEL A RESERVATION")
        bid = ask_valid("Book ID", validator.validate_book_id)
        if bid is None:
            print("Cancelled.")
        else:
            ok, msg = borrow_service.cancel_reservation(self._student_id(), bid)
            print_result(ok, msg)
        pause()

    def history(self):
        print_title("MY CIRCULATION HISTORY")
        history = borrow_service.get_user_history(self._student_id())
        if history is None:
            print_result(False, "Could not load your history.")
        else:
            print("\nCurrently borrowed:")
            print_table(LOAN_COLUMNS, history["current"])
            print("\nReservations:")
            print_table(RESERVATION_COLUMNS, history["reservations"])
            print("\nPast records (returned):")
            print_table(RETURNED_COLUMNS, history["returned"])
        pause()

    def search(self):
        print_title("SEARCH BOOKS")
        criteria = book_search_prompt()
        if criteria is not None:
            results = book_service.search_books(**criteria)
            print(f"\nFound {len(results)} book(s):")
            print_book_table(results)
        pause()

    def book_status(self):
        print_title("BOOK STATUS")
        bid = ask_valid("Book ID", validator.validate_book_id)
        if bid is None:
            print("Cancelled.")
        else:
            info = borrow_service.get_book_circulation(bid)
            if info is None:
                print_result(False, f"Book ID '{bid}' does not exist.")
            else:
                print()
                print_book_detail(info["book"])
                print("\nCurrent loans:")
                print_table(BOOK_LOAN_COLUMNS, info["loans"])
                print("\nReservation queue:")
                print_table(BOOK_RESERVATION_COLUMNS, info["reservations"])
        pause()

    def update_profile(self):
        print_title("UPDATE MY PROFILE")
        print("Press Enter to keep the current value.")
        password = ask_valid("New password (6-40 characters)", validator.validate_password, optional=True)
        if password is None:
            print("Cancelled.")
            pause()
            return
        if password:
            confirm_pwd = prompt("Confirm new password: ")
            if confirm_pwd != password:
                print_result(False, "Passwords do not match. No changes were made.")
                pause()
                return
        contact = ask_valid("New contact (phone/email)", validator.validate_contact, optional=True)
        if contact is None:
            print("Cancelled.")
            pause()
            return
        ok, msg = user_service.update_user(self._student_id(), password=password or None,
                                           tel=contact or None)
        print_result(ok, msg)
        pause()
