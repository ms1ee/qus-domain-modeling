"""Administrator tools for books: add, update, delete, search and status."""
from cli.book_search import BOOK_COLUMNS, book_to_row, search_books_interactive, show_book_status
from cli.console import ask, confirm, pause, print_header, print_table
from cli.menu import Menu, MenuItem
from services.book_service import book_service
from utils.validators import validator


def _report(ok: bool, message: str) -> None:
    print(("SUCCESS: " if ok else "FAILED: ") + message)
    pause()


class BookManagementMenu:
    def __init__(self) -> None:
        self.menu = Menu(
            "BOOK MANAGEMENT",
            [
                MenuItem("1", "List all books", self._list, "l"),
                MenuItem("2", "Add a book", self._add, "a"),
                MenuItem("3", "Update book information", self._update, "u"),
                MenuItem("4", "Delete a book", self._delete, "d"),
                MenuItem("5", "Search books", search_books_interactive, "s"),
                MenuItem("6", "Book status and circulation", self._status, "t"),
            ],
            help_topic="book_mgmt",
            admin_only=True,
        )

    def run(self) -> None:
        self.menu.run()

    def _list(self) -> None:
        print_header("ALL BOOKS")
        print_table([book_to_row(b) for b in book_service.get_all_books()], BOOK_COLUMNS)
        pause()

    def _add(self) -> None:
        print_header("ADD A BOOK")
        title = ask("Book title (1-30 characters)", validator.validate_book_name)
        if title is None:
            return
        book_id = ask("Book ID (letters, digits, hyphens; ISBN recommended)", validator.validate_book_id)
        if book_id is None:
            return
        if book_service.get_book_by_id(book_id) is not None:
            _report(False, f"Book ID '{book_id}' already exists. Use 'Update book information' instead.")
            return
        author = ask("Author (1-20 characters)", validator.validate_author)
        if author is None:
            return
        category = ask("Category (1-10 characters)", validator.validate_category, optional=True)
        if category is None:
            return
        publisher = ask("Publisher (1-30 characters)", validator.validate_publisher, optional=True)
        if publisher is None:
            return
        publish_time = ask("Publication date (YYYY-MM-DD)", validator.validate_date, optional=True)
        if publish_time is None:
            return
        stock = ask("Stock quantity (0-100000)", validator.validate_stock, optional=True)
        if stock is None:
            return
        ok, message = book_service.add_book(
            title, book_id, author, category or None, publisher or None,
            publish_time or None, stock or "0",
        )
        _report(ok, message)

    def _update(self) -> None:
        print_header("UPDATE BOOK")
        book_id = ask("Book ID to update", validator.validate_book_id)
        if book_id is None:
            return
        book = book_service.get_book_by_id(book_id)
        if book is None:
            _report(False, "Book not found.")
            return
        print(f"Current: title '{book.book_name}', author '{book.author}', stock {book.num_storage}.")
        print("Press Enter to keep the current value of any field.")
        title = ask("New title", validator.validate_book_name, optional=True)
        if title is None:
            return
        author = ask("New author", validator.validate_author, optional=True)
        if author is None:
            return
        category = ask("New category", validator.validate_category, optional=True)
        if category is None:
            return
        publisher = ask("New publisher", validator.validate_publisher, optional=True)
        if publisher is None:
            return
        publish_time = ask("New publication date (YYYY-MM-DD)", validator.validate_date, optional=True)
        if publish_time is None:
            return
        stock = ask("New stock quantity", validator.validate_stock, optional=True)
        if stock is None:
            return
        fields = {}
        if title:
            fields["book_name"] = title
        if author:
            fields["author"] = author
        if category:
            fields["category"] = category
        if publisher:
            fields["publisher"] = publisher
        if publish_time:
            fields["publish_time"] = publish_time
        if stock:
            fields["num_storage"] = stock
        if not fields:
            print("No changes were entered.")
            pause()
            return
        ok, message = book_service.update_book(book_id, **fields)
        _report(ok, message)

    def _delete(self) -> None:
        print_header("DELETE BOOK")
        book_id = ask("Book ID to delete", validator.validate_book_id)
        if book_id is None:
            return
        book = book_service.get_book_by_id(book_id)
        if book is None:
            _report(False, "Book not found.")
            return
        print(f"About to delete '{book.book_name}' (ID: {book.book_id}).")
        if not confirm("Delete this book? Its finished circulation history will also be removed."):
            print("Deletion cancelled.")
            pause()
            return
        ok, message = book_service.delete_book(book_id)
        _report(ok, message)

    def _status(self) -> None:
        print_header("BOOK STATUS")
        book_id = ask("Book ID", validator.validate_book_id)
        if book_id is None:
            return
        show_book_status(book_id)
