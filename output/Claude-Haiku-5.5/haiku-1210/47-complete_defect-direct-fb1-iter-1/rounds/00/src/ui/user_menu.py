"""Regular user menu: borrow, return, reserve, history and query functions."""
from services.borrow_service import borrow_service
from services.user_service import user_service
from ui.base_menu import Menu, MenuItem
from ui.common import (
    current_student_id,
    guard,
    prompt_book_id,
    print_books,
    require_login,
    search_books_interactive,
    show_book_details,
)
from ui.console import print_result, print_section, print_table


class UserMenu:
    """Menu for regular users (also reachable by administrators)."""

    def __init__(self):
        self.menu = Menu("REGULAR USER MENU", [
            MenuItem("Borrow a book", guard(self.borrow), "w"),
            MenuItem("Return a book", guard(self.return_book), "r"),
            MenuItem("Reserve a book (join queue)", guard(self.reserve), "v"),
            MenuItem("Cancel a reservation", guard(self.cancel_reservation), "c"),
            MenuItem("My borrowing history", guard(self.history), "m"),
            MenuItem("Search books", guard(self.search), "f"),
            MenuItem("Book status and circulation details", guard(self.status), "s"),
        ])

    def run(self):
        if not require_login():
            return
        self.menu.run()

    def borrow(self):
        book_id = prompt_book_id()
        print_result(*borrow_service.borrow_book(current_student_id(), book_id))

    def return_book(self):
        book_id = prompt_book_id()
        print_result(*borrow_service.return_book(current_student_id(), book_id))

    def reserve(self):
        book_id = prompt_book_id()
        print_result(*borrow_service.reserve_book(current_student_id(), book_id))

    def cancel_reservation(self):
        book_id = prompt_book_id()
        print_result(*borrow_service.cancel_reservation(current_student_id(), book_id))

    def history(self):
        data = borrow_service.get_user_history(current_student_id())
        print_section(f"Currently borrowed ({len(data['borrowing'])})")
        print_table(data["borrowing"], [
            ("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed on"),
            ("due_date", "Due date"), ("overdue", "Overdue"),
        ])
        print_section(f"Reservation queue ({len(data['reservations'])})")
        print_table(data["reservations"], [
            ("BookId", "Book ID"), ("BookName", "Title"), ("BookingState", "Queue No."),
        ])
        print_section(f"Past records - returned ({len(data['returned'])})")
        print_table(data["returned"], [
            ("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed on"),
            ("ReturnTime", "Returned on"),
        ])

    def search(self):
        search_books_interactive()

    def status(self):
        book_id = prompt_book_id()
        show_book_details(book_id)
