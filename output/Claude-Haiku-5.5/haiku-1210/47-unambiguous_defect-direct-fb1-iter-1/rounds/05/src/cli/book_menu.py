"""Book management (administrators) and book query functions (all users)."""
from cli.console import (
    Menu,
    MenuItem,
    ask,
    ask_keep,
    confirm,
    pause,
    print_header,
    print_table,
    report_result,
)
from cli.help_menu import show_help_menu
from config.settings import LOW_STOCK_THRESHOLD
from services.book_service import book_service
from services.borrow_service import borrow_service
from utils.validators import validator

BOOK_TABLE_COLUMNS = [
    ("BookId", "Book ID"),
    ("BookName", "Title"),
    ("Auth", "Author"),
    ("Category", "Category"),
    ("Publisher", "Publisher"),
    ("NumStorage", "Stock"),
    ("NumCanBorrow", "Available"),
    ("NumBookinged", "Reserved"),
]


def show_book_details(book):
    fields = [
        ("BookId", "Book ID"),
        ("BookName", "Title"),
        ("Auth", "Author"),
        ("Category", "Category"),
        ("Publisher", "Publisher"),
        ("PublishTime", "Publish date"),
        ("NumStorage", "Total stock"),
        ("NumCanBorrow", "Available"),
        ("NumBookinged", "Reservations"),
    ]
    for key, title in fields:
        value = book.get(key)
        print(f"  {title:<14}: {'-' if value in (None, '') else value}")


def _search_by(kind):
    validators = {
        "title": validator.validate_book_title,
        "author": validator.validate_author,
        "category": validator.validate_category,
        "book_id": validator.validate_book_id,
        "publisher": validator.validate_publisher,
    }
    labels = {
        "title": "Title keyword (fuzzy match)",
        "author": "Author name (exact match)",
        "category": "Category (exact match)",
        "book_id": "Book ID (exact match)",
        "publisher": "Publisher (exact match)",
    }
    print_header(f"Search Books by {kind.replace('_', ' ').title()}")
    value = ask(labels[kind], validators[kind])
    rows = book_service.search_books(**{kind: value})
    print(f"\nFound {len(rows)} book(s).")
    print_table(rows, BOOK_TABLE_COLUMNS)
    pause()


def search_books_interactive():
    menu = Menu(
        "Search Books",
        [
            MenuItem("1", "t", "Fuzzy search by title", lambda: _search_by("title")),
            MenuItem("2", "a", "Exact search by author", lambda: _search_by("author")),
            MenuItem("3", "c", "Filter by category", lambda: _search_by("category")),
            MenuItem("4", "i", "Exact search by book ID", lambda: _search_by("book_id")),
            MenuItem("5", "p", "Search by publisher", lambda: _search_by("publisher")),
            MenuItem("6", "l", "List all books", list_all_books),
        ],
        back_label="Back",
        back_shortcut="b",
        help_callback=show_help_menu,
    )
    menu.run()


def list_all_books():
    print_header("All Books")
    rows = book_service.get_all_books()
    print(f"Total: {len(rows)} book(s).")
    print_table(rows, BOOK_TABLE_COLUMNS)
    pause()


def show_book_status_interactive():
    print_header("Book Status Query")
    book_id = ask("Book ID", validator.validate_book_id)
    data = borrow_service.get_book_circulation(book_id)
    if data is None:
        report_result(False, f"Book ID {book_id} does not exist.")
        pause()
        return
    print("\n-- Book details --")
    show_book_details(data["book"])
    print("\n-- Current borrowers --")
    print_table(data["borrowers"], [("StudentId", "Student ID"), ("Name", "Name"),
                                    ("BorrowTime", "Borrowed"), ("DueDate", "Due date"),
                                    ("Status", "Status")])
    print("\n-- Reservation queue --")
    print_table(data["queue"], [("QueuePosition", "Queue #"), ("StudentId", "Student ID"), ("Name", "Name")])
    pause()


def _ask_new_book_id():
    while True:
        book_id = ask("Book ID (unique, 1-30 characters)", validator.validate_book_id)
        if book_service.get_book_by_id(book_id) is not None:
            print(f"Book ID {book_id} already exists. Please choose another ID.")
            continue
        return book_id


def add_book_interactive():
    print_header("Add New Book")
    book_id = _ask_new_book_id()
    title = ask("Book title (1-30 characters)", validator.validate_book_title)
    author = ask("Author (1-20 characters)", validator.validate_author)
    category = ask("Category (optional, max 10 characters)", validator.validate_category, required=False)
    publisher = ask("Publisher (optional, max 30 characters)", validator.validate_publisher, required=False)
    publish_time = ask("Publication date YYYY-MM-DD (optional)", validator.validate_date, required=False)
    stock = ask("Stock quantity (non-negative integer)", validator.validate_non_negative_int)
    ok, message = book_service.add_book(
        title, book_id, author, category or None, publisher or None, publish_time or None, stock
    )
    report_result(ok, message)
    if ok:
        saved = book_service.get_book_by_id(book_id)
        if saved:
            print("\nSaved record:")
            show_book_details(saved)
    pause()


def update_book_interactive():
    print_header("Update Book Information")
    book_id = ask("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        report_result(False, f"Book ID {book_id} does not exist.")
        pause()
        return
    print("\nCurrent record:")
    show_book_details(book)
    print("\nPress Enter to keep the current value.")
    changes = {
        "book_name": ask_keep("Title", book["BookName"], validator.validate_book_title),
        "auth": ask_keep("Author", book["Auth"], validator.validate_author),
        "category": ask_keep("Category", book["Category"], validator.validate_category),
        "publisher": ask_keep("Publisher", book["Publisher"], validator.validate_publisher),
        "publish_time": ask_keep("Publication date", book["PublishTime"], validator.validate_date),
        "num_storage": ask_keep("Total stock", book["NumStorage"], validator.validate_non_negative_int),
    }
    changes = {key: value for key, value in changes.items() if value is not None}
    if not changes:
        print("No changes entered.")
        pause()
        return
    ok, message = book_service.update_book(book_id, **changes)
    report_result(ok, message)
    if ok:
        print("\nUpdated record (confirmed from database):")
        show_book_details(book_service.get_book_by_id(book_id) or {})
    pause()


def delete_book_interactive():
    print_header("Delete Book")
    book_id = ask("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        report_result(False, f"Book ID {book_id} does not exist.")
        pause()
        return
    show_book_details(book)
    if not confirm(f"Are you sure you want to delete '{book['BookName']}' ({book_id})? This cannot be undone"):
        print("Deletion cancelled.")
        pause()
        return
    ok, message = book_service.delete_book(book_id)
    report_result(ok, message)
    pause()


def low_stock_hint():
    rows = book_service.get_low_stock_books(LOW_STOCK_THRESHOLD)
    if rows:
        print(f"Note: {len(rows)} book(s) currently have fewer than {LOW_STOCK_THRESHOLD} copies.")


def run_book_management():
    menu = Menu(
        "BOOK MANAGEMENT",
        [
            MenuItem("1", "a", "Add a book", add_book_interactive),
            MenuItem("2", "u", "Update book information", update_book_interactive),
            MenuItem("3", "d", "Delete a book", delete_book_interactive),
            MenuItem("4", "s", "Search books", search_books_interactive),
            MenuItem("5", "t", "Book status query", show_book_status_interactive),
            MenuItem("6", "l", "List all books", list_all_books),
        ],
        back_label="Back to administrator menu",
        back_shortcut="b",
        help_callback=show_help_menu,
    )
    menu.run()
