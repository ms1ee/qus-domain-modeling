"""Menu for regular users (administrators can open it as well)."""
from cli.help_menu import run_help_menu
from cli.ui import (CancelInput, ask, ask_new_password, ask_password, ask_validated, choose,
                    print_error, print_header, print_info, print_loans, print_books, report)
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.query_service import query_service
from services.user_service import user_service
from utils.validators import validator

USER_OPTIONS = [
    ("o", "Borrow a book"),
    ("r", "Return a book"),
    ("v", "Reserve a book"),
    ("s", "Search books"),
    ("h", "My circulation history"),
    ("t", "Book status"),
    ("p", "Change password"),
    ("g", "Help"),
    ("x", "Logout"),
]


class UserMenu:
    def run(self) -> None:
        actions = [self.borrow, self.return_book, self.reserve, self.search, self.history,
                   self.book_status, self.change_password, run_help_menu]
        while True:
            user = auth_service.current_user
            if user is None:
                print_error("You must be logged in to use this menu.")
                return
            index = choose(f"USER MENU - {user.name} ({user.student_id}, {user.role})", USER_OPTIONS)
            if index is None or index == 8:
                return
            try:
                actions[index]()
            except CancelInput:
                print_info("Action cancelled.")

    def borrow(self) -> None:
        user = auth_service.current_user
        book_id = ask_validated("Book ID", validator.validate_book_id)
        ok, message = borrow_service.borrow_book(user.student_id, book_id)
        report(ok, message)

    def return_book(self) -> None:
        user = auth_service.current_user
        book_id = ask_validated("Book ID", validator.validate_book_id)
        ok, message = borrow_service.return_book(user.student_id, book_id)
        report(ok, message)

    def reserve(self) -> None:
        user = auth_service.current_user
        book_id = ask_validated("Book ID", validator.validate_book_id)
        ok, message = borrow_service.reserve_book(user.student_id, book_id)
        report(ok, message)

    def search(self) -> None:
        print_header("BOOK SEARCH (leave blank to skip a condition)")
        title = ask("Title keyword", allow_empty=True)
        author = ask("Author (exact)", allow_empty=True)
        category = ask("Category (exact)", allow_empty=True)
        book_id = ask("Book ID (exact)", allow_empty=True)
        publisher = ask("Publisher (exact)", allow_empty=True)
        if not any([title, author, category, book_id, publisher]):
            print_error("Enter at least one search condition.")
            return
        books = query_service.search_books(title or None, author or None, category or None,
                                           book_id or None, publisher or None)
        print(f"{len(books)} book(s) found.")
        print_books(books)

    def history(self) -> None:
        user = auth_service.current_user
        data = query_service.get_user_history(user.student_id)
        print_header("CURRENT LOANS")
        print_loans(data["borrowing"])
        print_header("RESERVATIONS")
        print_loans(data["reserved"])
        print_header("PAST RECORDS (RETURNED)")
        print_loans(data["returned"])

    def book_status(self) -> None:
        book_id = ask_validated("Book ID", validator.validate_book_id)
        status = query_service.get_book_status(book_id)
        if status is None:
            print_error("Book not found.")
            return
        book = status["book"]
        print_header(f"BOOK STATUS: {book.title}")
        print(f"Book ID    : {book.book_id}")
        print(f"Author     : {book.author}")
        print(f"Category   : {book.category or '-'}")
        print(f"Publisher  : {book.publisher or '-'}")
        print(f"Published  : {book.publish_time or '-'}")
        print(f"Stock      : {book.stock_quantity}")
        print(f"Available  : {book.available_quantity}")
        print(f"Reserved   : {book.reserved_quantity}")
        print_header("CURRENT BORROWERS")
        print_loans(status["borrowers"])
        print_header("RESERVATION QUEUE")
        print_loans(status["queue"])
        print(f"Completed loans: {status['returned_count']}")

    def change_password(self) -> None:
        user = auth_service.current_user
        old_password = ask_password("Current password")
        new_password = ask_new_password()
        ok, message = user_service.change_password(user.student_id, old_password, new_password)
        if ok:
            auth_service.current_user = user_service.get_user_by_id(user.student_id)
        report(ok, message)
