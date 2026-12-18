"""Book management menu (administrators) and book query actions shared with users."""
from cli.io_utils import ask, ask_update, confirm, ensure_admin, print_table, prompt
from cli.menu import Menu, MenuItem
from services.book_service import book_service
from services.borrow_service import borrow_service
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID", 14), ("BookName", "Title", 24), ("Auth", "Author", 14),
    ("Category", "Category", 10), ("Publisher", "Publisher", 16),
    ("PublishTime", "Published", 11), ("NumStorage", "Stock", 6),
    ("NumCanBorrow", "Available", 9), ("NumBookinged", "Reserved", 8),
]


def _show_book_details(book):
    labels = [
        ("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"),
        ("Category", "Category"), ("Publisher", "Publisher"), ("PublishTime", "Publish date"),
        ("NumStorage", "Stock quantity"), ("NumCanBorrow", "Available to loan"),
        ("NumBookinged", "Reservations"), ("TotalBorrows", "Times borrowed"),
    ]
    for key, label in labels:
        value = book.get(key)
        print(f"  {label:<18}: {'-' if value in (None, '') else value}")


def search_books_action():
    print("Enter one or more search conditions. Leave a field blank to skip it.")
    title = ask("Title keyword (partial match)", validator.validate_search_text, optional=True)
    author = ask("Author (exact)", validator.validate_search_text, optional=True)
    category = ask("Category (exact)", validator.validate_search_text, optional=True)
    publisher = ask("Publisher (exact)", validator.validate_search_text, optional=True)
    book_id = ask("Book ID (exact)", validator.validate_search_text, optional=True)
    if not any([title, author, category, publisher, book_id]):
        print("Please provide at least one search condition.")
        return
    results = book_service.search_books(title or None, author or None, category or None,
                                        publisher or None, book_id or None)
    print_table(results, BOOK_COLUMNS)


def book_status_action():
    bid = ask("Book ID", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print(f"Book '{bid}' was not found.")
        return
    print("\n-- Book details --")
    _show_book_details(book)
    circulation = borrow_service.get_book_circulation(bid)
    print("\n-- Current borrowers --")
    print_table(circulation["borrowers"], [
        ("StudentId", "Student ID", 12), ("Name", "Name", 16),
        ("BorrowTime", "Borrowed", 11), ("DueDate", "Due date", 11), ("Overdue", "Overdue", 8),
    ])
    print("\n-- Reservation queue --")
    print_table(circulation["queue"], [
        ("BookingState", "Queue no.", 9), ("StudentId", "Student ID", 12), ("Name", "Name", 16),
    ])


def add_book_action():
    if not ensure_admin():
        return
    name = ask("Book title (1-30 characters)", validator.validate_book_name)
    bid = ask("Book ID (letters, digits, '-', '_', '.'; ISBN recommended)", validator.validate_book_id)
    if book_service.get_book_by_id(bid) is not None:
        print(f"Book ID '{bid}' already exists. Use 'Update book' to change it.")
        return
    author = ask("Author", validator.validate_author)
    category = ask("Category (optional)", validator.validate_category, optional=True)
    publisher = ask("Publisher (optional)", validator.validate_publisher, optional=True)
    publish = ask("Publication date YYYY-MM-DD (optional)", validator.validate_optional_date, optional=True)
    stock = ask("Stock quantity", validator.validate_stock)
    _, message = book_service.add_book(name, bid, author, category or None, publisher or None,
                                       publish or None, int(stock))
    print(message)


def update_book_action():
    if not ensure_admin():
        return
    bid = ask("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print(f"Book '{bid}' was not found.")
        return
    print("Current information:")
    _show_book_details(book)
    print("Press Enter to keep a value. Type '-' to clear an optional field.")
    name = ask_update("Title", validator.validate_book_name, allow_clear=False)
    author = ask_update("Author", validator.validate_author, allow_clear=False)
    category = ask_update("Category", validator.validate_category)
    publisher = ask_update("Publisher", validator.validate_publisher)
    publish = ask_update("Publication date (YYYY-MM-DD)", validator.validate_optional_date)
    stock = ask_update("Stock quantity", validator.validate_stock, allow_clear=False)
    _, message = book_service.update_book(bid, name, author, category, publisher, publish, stock)
    print(message)


def delete_book_action():
    if not ensure_admin():
        return
    bid = ask("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print(f"Book '{bid}' was not found.")
        return
    print(f"You are about to delete '{book['BookName']}' ({bid}).")
    if not confirm("Delete this book permanently?"):
        print("Deletion cancelled.")
        return
    _, message = book_service.delete_book(bid)
    print(message)


def list_books_action():
    print_table(book_service.get_all_books(), BOOK_COLUMNS)


def run_book_menu():
    if not ensure_admin():
        return
    items = [
        MenuItem("a", "Add book", add_book_action),
        MenuItem("e", "Update book information", update_book_action),
        MenuItem("x", "Delete book", delete_book_action),
        MenuItem("s", "Search books", search_books_action),
        MenuItem("k", "Book status", book_status_action),
        MenuItem("l", "List all books", list_books_action),
    ]
    Menu("Book Management", items).run()
