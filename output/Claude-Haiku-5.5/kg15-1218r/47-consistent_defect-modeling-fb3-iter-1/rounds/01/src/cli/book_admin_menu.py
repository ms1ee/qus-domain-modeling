"""Level-2 menu: administrator book management."""
from cli.book_view import BOOK_COLUMNS, print_book_detail, print_book_status, print_books, search_books_interactive
from cli.common import ask, ask_valid, confirm, pause, print_result, print_title, require_role
from cli.menu import Menu, MenuOption
from services.book_service import book_service
from utils.validators import validator


class BookManagementMenu:
    """Add, update, delete, search and inspect books."""

    def run(self) -> None:
        if not require_role(admin=True):
            return
        Menu("BOOK MANAGEMENT", [
            MenuOption("Add a book", self.add_book, "a"),
            MenuOption("Update book information", self.update_book, "u"),
            MenuOption("Delete a book", self.delete_book, "d"),
            MenuOption("Search books", search_books_interactive, "s"),
            MenuOption("List all books", self.list_books, "l"),
            MenuOption("View book status", self.book_status, "t"),
        ]).run()

    def add_book(self) -> None:
        print_title("ADD BOOK")
        book_id = ask_valid("Book ID (letters, digits, hyphens; max 30): ", validator.validate_book_id)
        title = ask_valid("Title (max 30 characters): ", validator.validate_book_title)
        author = ask_valid("Author (max 20 characters): ", validator.validate_author)
        category = ask_valid("Category (optional, max 10): ", validator.validate_category, optional=True)
        publisher = ask_valid("Publisher (optional, max 30): ", validator.validate_publisher, optional=True)
        publish_time = ask_valid("Publication date YYYY-MM-DD (optional): ",
                                 lambda v: validator.validate_date(v, allow_empty=True), optional=True)
        stock = ask_valid("Stock quantity (non-negative integer): ", validator.validate_stock)
        ok, message = book_service.add_book(title, book_id, author, category or None,
                                            publisher or None, publish_time or None,
                                            validator.to_int(stock))
        print_result(ok, message)
        pause()

    def _pick_book(self):
        book_id = ask_valid("Book ID: ", validator.validate_book_id)
        book = book_service.get_book_by_id(book_id)
        if book is None:
            print_result(False, f"No book with ID {book_id}.")
            pause()
        return book

    def update_book(self) -> None:
        book = self._pick_book()
        if book is None:
            return
        print_book_detail(book)
        print("\nPress Enter to keep the current value.")
        changes = {}
        title = ask_valid("New title: ", validator.validate_book_title, optional=True)
        if title:
            changes["book_name"] = title
        author = ask_valid("New author: ", validator.validate_author, optional=True)
        if author:
            changes["auth"] = author
        category = ask_valid("New category: ", validator.validate_category, optional=True)
        if category:
            changes["category"] = category
        publisher = ask_valid("New publisher: ", validator.validate_publisher, optional=True)
        if publisher:
            changes["publisher"] = publisher
        publish_time = ask_valid("New publication date (YYYY-MM-DD): ",
                                 lambda v: validator.validate_date(v, allow_empty=True), optional=True)
        if publish_time:
            changes["publish_time"] = publish_time
        stock = ask_valid("New stock quantity: ", validator.validate_stock, optional=True)
        if stock:
            changes["num_storage"] = validator.to_int(stock)
        if not changes:
            print("No changes entered.")
            pause()
            return
        ok, message = book_service.update_book(book.book_id, **changes)
        print_result(ok, message)
        pause()

    def delete_book(self) -> None:
        book = self._pick_book()
        if book is None:
            return
        print_book_detail(book)
        if not confirm(f"Permanently delete book '{book.book_name}' ({book.book_id})?"):
            print("Deletion cancelled.")
            pause()
            return
        ok, message = book_service.delete_book(book.book_id)
        print_result(ok, message)
        pause()

    def list_books(self) -> None:
        books = book_service.get_all_books()
        print_title(f"ALL BOOKS ({len(books)})")
        print_books(books)
        pause()

    def book_status(self) -> None:
        book = self._pick_book()
        if book is None:
            return
        status = book_service.get_book_status(book.book_id)
        if status:
            print_book_status(status, show_borrowers=True)
        pause()
