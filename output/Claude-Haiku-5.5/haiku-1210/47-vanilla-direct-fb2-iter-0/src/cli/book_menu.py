"""Book search, book status and book management menus."""
from cli.console import (
    ask_text, confirm, print_book_details, print_book_table, print_error, print_info,
    print_section, print_success, print_table,
)
from cli.menu import Menu, MenuItem, require_admin
from services.book_service import book_service
from services.circulation_service import circulation_service
from utils.database import DatabaseError
from utils.validators import validator


def _report(ok, message):
    if ok:
        print_success(message)
    else:
        print_error(message)


def search_books_interactive():
    """Multi-condition book search. Leave fields empty to skip them."""
    print_info("Leave a field empty to skip it. At least one condition is required.")
    title = ask_text("Title keyword (fuzzy match)", optional=True)
    author = ask_text("Author (exact match)", validator.validate_author, optional=True)
    category = ask_text("Category (exact match)", validator.validate_category, optional=True)
    book_id = ask_text("Book ID (exact match)", validator.validate_book_id, optional=True)
    publisher = ask_text("Publisher (exact match)", validator.validate_publisher, optional=True)
    if not any([title, author, category, book_id, publisher]):
        print_error("Please specify at least one search condition.")
        return
    books = book_service.search_books(title=title, author=author, category=category,
                                      book_id=book_id, publisher=publisher)
    print_book_table(books)


def show_book_status():
    """Show book details, current loans and the reservation queue."""
    book_id = ask_text("Book ID", validator.validate_book_id)
    status = circulation_service.get_book_status(book_id)
    if status is None:
        print_error(f"No book found with ID '{book_id}'.")
        return
    print_section("Book details")
    print_book_details(status["book"])
    book = status["book"]
    state = "Available" if int(book["NumCanBorrow"] or 0) > 0 else "Out of stock"
    print_info(f"  {'Status':<13}: {state}")
    print_section("Current loans")
    rows = [[r["StudentId"], r["Name"], r["BorrowTime"], r["DueDate"],
             "OVERDUE" if r["Overdue"] else "On time"] for r in status["loans"]]
    print_table(["Student ID", "Name", "Borrowed", "Due date", "Status"], rows)
    print_section("Reservation queue")
    rows = [[r["BookingState"] if "BookingState" in r else i + 1, r["StudentId"], r["Name"], r["BorrowTime"]]
            for i, r in enumerate(status["reservations"])]
    print_table(["Queue #", "Student ID", "Name", "Requested"], rows)


class BookManagementMenu:
    def __init__(self):
        self.menu = Menu("BOOK MANAGEMENT", [
            MenuItem(1, "a", "Add a book", self.add_book),
            MenuItem(2, "e", "Update book information", self.update_book),
            MenuItem(3, "d", "Delete a book", self.delete_book),
            MenuItem(4, "s", "Search books", search_books_interactive),
            MenuItem(5, "l", "List all books", self.list_books),
            MenuItem(6, "t", "Book status & reservation queue", show_book_status),
        ], help_topic="book")

    def run(self):
        if not require_admin():
            return False
        return self.menu.run()

    @staticmethod
    def _validate_new_book_id(raw):
        ok, error = validator.validate_book_id(raw)
        if not ok:
            return ok, error
        if book_service.get_book_by_id(raw) is not None:
            return False, f"Book ID '{raw}' already exists. Please use a unique ID."
        return True, ""

    def add_book(self):
        if not require_admin():
            return
        print_section("Add a new book (optional fields may be left empty)")
        title = ask_text("Title (1-30 characters)", validator.validate_book_title)
        book_id = ask_text("Book ID (unique, ISBN recommended)", self._validate_new_book_id)
        author = ask_text("Author (1-20 characters)", validator.validate_author)
        category = ask_text("Category (optional, 1-10 characters)", validator.validate_category, optional=True)
        publisher = ask_text("Publisher (optional)", validator.validate_publisher, optional=True)
        publish_time = ask_text("Publication date YYYY-MM-DD (optional)", validator.validate_date, optional=True)
        stock = ask_text("Stock quantity (non-negative integer)", validator.validate_stock)
        ok, message = book_service.add_book(title, book_id, author, category, publisher,
                                            publish_time, int(stock))
        _report(ok, message)

    def update_book(self):
        if not require_admin():
            return
        book_id = ask_text("Book ID to update", validator.validate_book_id)
        book = book_service.get_book_by_id(book_id)
        if book is None:
            print_error(f"No book found with ID '{book_id}'.")
            return
        print_book_details(book)
        print_info("Press Enter to keep the current value of a field.")
        title = ask_text("New title", validator.validate_book_title, optional=True)
        author = ask_text("New author", validator.validate_author, optional=True)
        category = ask_text("New category", validator.validate_category, optional=True)
        publisher = ask_text("New publisher", validator.validate_publisher, optional=True)
        publish_time = ask_text("New publication date (YYYY-MM-DD)", validator.validate_date, optional=True)
        stock = ask_text("New stock quantity", validator.validate_stock, optional=True)
        ok, message = book_service.update_book(
            book_id, book_name=title, auth=author, category=category, publisher=publisher,
            publish_time=publish_time, num_storage=int(stock) if stock is not None else None)
        _report(ok, message)

    def delete_book(self):
        if not require_admin():
            return
        book_id = ask_text("Book ID to delete", validator.validate_book_id)
        book = book_service.get_book_by_id(book_id)
        if book is None:
            print_error(f"No book found with ID '{book_id}'.")
            return
        print_book_details(book)
        print_info("Warning: deletion is permanent. Books with circulation records cannot be deleted.")
        if not confirm(f"Are you sure you want to delete '{book['BookName']}' ({book_id})?"):
            print_info("Deletion cancelled.")
            return
        ok, message = book_service.delete_book(book_id)
        _report(ok, message)

    def list_books(self):
        if not require_admin():
            return
        print_book_table(book_service.get_all_books())
