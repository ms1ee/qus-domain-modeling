"""Book management and query screens (add, search, status, update, delete)."""
from config import settings
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import due_date_of, is_overdue
from ui.console import (
    ask, ask_update, ask_valid, confirm, print_error, print_info, print_table, print_title, show_result,
)
from ui.menu import Menu, MenuItem
from utils.validators import validator

BOOK_MENU_HELP = (
    "Book management\n"
    "  Add (a): enter all book details; Book ID must be unique.\n"
    "  Search (s): title is a partial match; author, category, publisher and Book ID are exact.\n"
    "  Status (v): details, current loans and the reservation queue of one book.\n"
    "  Update (u): press Enter to keep a value; '-' clears an optional value.\n"
    "  Delete (d): permanently removes a book after confirmation.\n"
)

_BOOK_HEADERS = ["Book ID", "Title", "Author", "Category", "Publisher", "Published", "Stock", "Available", "Reserved"]


def prompt_book_id(prompt: str = "Book ID: "):
    """Ask for a book ID with format validation. Returns None when cancelled."""
    return ask_valid(prompt, validator.validate_book_id)


def _print_books(books):
    print_table(
        _BOOK_HEADERS,
        [[b.bookId, b.bookName, b.author, b.category, b.publisher, b.publishTime,
          b.numStorage, b.numCanBorrow, b.numBookinged] for b in books],
    )


def search_books_interactive():
    """Multi-condition book search (any combination of criteria)."""
    print_info("Search books - leave a field empty to skip it.")
    title = ask("Title keyword (partial match): ")
    author = ask("Author (exact): ")
    category = ask("Category (exact): ")
    publisher = ask("Publisher (exact): ")
    book_id = ask("Book ID (exact): ")
    if not any([title, author, category, publisher, book_id]):
        print_error("Please enter at least one search criterion.")
        return
    if book_id:
        ok, error = validator.validate_book_id(book_id)
        if not ok:
            print_error(error)
            return
    books = book_service.search_books(
        title=title or None,
        author=author or None,
        category=category or None,
        book_id=book_id or None,
        publisher=publisher or None,
    )
    print_info(f"{len(books)} book(s) found.")
    _print_books(books)


def show_book_status():
    """Show book details and its circulation status."""
    book_id = prompt_book_id("Book ID: ")
    if book_id is None:
        return
    status = book_service.get_book_status(book_id)
    if status is None:
        print_error("Book not found, or the status could not be loaded.")
        return
    book = status["book"]
    print_title(f"Book Status: {book.bookName}")
    print_info(f"Book ID   : {book.bookId}")
    print_info(f"Author    : {book.author}")
    print_info(f"Category  : {book.category or '-'}")
    print_info(f"Publisher : {book.publisher or '-'}")
    print_info(f"Published : {book.publishTime or '-'}")
    print_info(f"Stock: {book.numStorage} | Available: {book.numCanBorrow} | Reserved: {book.numBookinged}")
    print_info("\nCurrent loans:")
    print_table(
        ["Student ID", "Borrowed", "Due date", "Status"],
        [[r.studentId, r.borrowTime, due_date_of(r.borrowTime),
          "OVERDUE" if is_overdue(r.borrowTime) else "On loan"] for r in status["active_loans"]],
    )
    print_info("\nReservation queue:")
    print_table(
        ["Queue no.", "Student ID", "Reserved on"],
        [[r.bookingState, r.studentId, r.createTime] for r in status["reservations"]],
    )


class BookManagementMenu:
    """Administrator book management screen."""

    def __init__(self):
        self.menu = Menu(
            "Book Management",
            [
                MenuItem("Add a book", self.add_book, "a"),
                MenuItem("Search books", search_books_interactive, "s"),
                MenuItem("View book status", show_book_status, "v"),
                MenuItem("Update book information", self.update_book, "u"),
                MenuItem("Delete a book", self.delete_book, "d"),
            ],
            help_text=BOOK_MENU_HELP,
        )

    def run(self):
        if not auth_service.is_admin():
            print_error("Administrator permission is required.")
            return
        self.menu.run()

    def add_book(self):
        print_title("Add a Book")
        title = ask_valid("Title: ", validator.validate_book_title)
        if title is None:
            return
        book_id = ask_valid("Book ID (ISBN recommended): ", validator.validate_book_id)
        if book_id is None:
            return
        author = ask_valid("Author: ", validator.validate_author)
        if author is None:
            return
        category = ask_valid("Category (optional): ", validator.validate_category, optional=True)
        if category is None:
            return
        publisher = ask_valid("Publisher (optional): ", validator.validate_publisher, optional=True)
        if publisher is None:
            return
        publish_time = ask_valid("Publication date YYYY-MM-DD (optional): ", validator.validate_optional_date, optional=True)
        if publish_time is None:
            return
        stock = ask_valid(
            "Stock quantity [0]: ",
            lambda v: validator.validate_non_negative_int(v),
            optional=True,
        )
        if stock is None:
            return
        ok, message = book_service.add_book(
            title, book_id, author, category or None, publisher or None, publish_time or None, stock or "0"
        )
        show_result(ok, message)

    def update_book(self):
        book_id = prompt_book_id("Book ID to update (b to cancel): ")
        if book_id is None:
            return
        book = book_service.get_book_by_id(book_id)
        if book is None:
            print_error("Book not found.")
            return
        print_info("Press Enter to keep the current value.")
        book_name = ask_update("Title", book.bookName, validator.validate_book_title)
        author = ask_update("Author", book.author, validator.validate_author)
        category = ask_update("Category", book.category, validator.validate_category, clearable=True)
        publisher = ask_update("Publisher", book.publisher, validator.validate_publisher, clearable=True)
        publish_time = ask_update("Publication date", book.publishTime, validator.validate_date, clearable=True)
        num_storage = ask_update(
            "Stock quantity", book.numStorage, lambda v: validator.validate_non_negative_int(v)
        )
        ok, message = book_service.update_book(
            book_id,
            book_name=book_name,
            author=author,
            category=category,
            publisher=publisher,
            publish_time=publish_time,
            num_storage=num_storage,
        )
        show_result(ok, message)

    def delete_book(self):
        book_id = prompt_book_id("Book ID to delete (b to cancel): ")
        if book_id is None:
            return
        book = book_service.get_book_by_id(book_id)
        if book is None:
            print_error("Book not found.")
            return
        if not confirm(f"Permanently delete '{book.bookName}' ({book.bookId})? This cannot be undone."):
            print_info("Deletion cancelled.")
            return
        ok, message = book_service.delete_book(book_id)
        show_result(ok, message)
