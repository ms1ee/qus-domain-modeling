"""Book management: add, search, update, delete, list and circulation status."""

from cli.console import ask, choose, confirm, print_error, print_info, print_success, print_table, print_title, report, run_guarded
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from utils.validators import validator

BOOK_COLUMNS = [
    ("book_id", "Book ID"),
    ("book_name", "Title"),
    ("auth", "Author"),
    ("category", "Category"),
    ("publisher", "Publisher"),
    ("publish_time", "Publish date"),
    ("num_storage", "Stock"),
    ("num_can_borrow", "Available"),
    ("num_booked", "Reserved"),
]
LOAN_COLUMNS = [
    ("student_id", "Student ID"),
    ("name", "Name"),
    ("borrow_time", "Borrowed"),
    ("due_date", "Due date"),
    ("overdue", "Overdue"),
]
QUEUE_COLUMNS = [
    ("queue", "Queue No."),
    ("student_id", "Student ID"),
    ("name", "Name"),
    ("reserved_on", "Reserved on"),
]


def search_books_interactive():
    print_title("BOOK SEARCH")
    print("Leave a condition empty to skip it. Filled conditions are combined with AND.")
    title = ask("Title keyword (fuzzy match)", validate=validator.validate_book_title, optional=True)
    author = ask("Author (exact match)", validate=validator.validate_author, optional=True)
    category = ask("Category (exact match)", validate=validator.validate_category, optional=True)
    publisher = ask("Publisher (exact match)", validate=validator.validate_publisher, optional=True)
    book_id = ask("Book ID (exact match)", validate=validator.validate_book_id, optional=True)
    if not any([title, author, category, publisher, book_id]):
        print_error("Enter at least one search condition.")
        return
    results = book_service.search_books(
        title=title, author=author, category=category, book_id=book_id, publisher=publisher
    )
    print_info(f"{len(results)} book(s) found.")
    print_table([book.to_dict() for book in results], BOOK_COLUMNS)


def show_book_status():
    print_title("BOOK STATUS")
    book_id = ask("Book ID", validate=validator.validate_book_id)
    status = borrow_service.get_book_status(book_id)
    if status is None:
        print_error("Book not found, or the database is unavailable.")
        return
    book = status["book"]
    print_table([book.to_dict()], BOOK_COLUMNS)
    print(f"Available copies: {book.num_can_borrow} of {book.num_storage}. Reservations: {book.num_booked}.")
    print_title(f"CURRENT LOANS ({len(status['active_loans'])})")
    print_table(status["active_loans"], LOAN_COLUMNS)
    print_title(f"RESERVATION QUEUE ({len(status['reservations'])})")
    print_table(status["reservations"], QUEUE_COLUMNS)


def list_all_books():
    books = book_service.get_all_books()
    print_info(f"{len(books)} book(s) in the catalogue.")
    print_table([book.to_dict() for book in books], BOOK_COLUMNS)


def add_book_flow():
    print_title("ADD BOOK")
    title = ask("Book title (1-30 characters)", validate=validator.validate_book_title)
    book_id = ask("Book ID (1-30 characters, ISBN recommended)", validate=validator.validate_book_id)
    author = ask("Author (1-20 characters)", validate=validator.validate_author)
    category = ask("Category (1-10 characters)", validate=validator.validate_category, optional=True)
    publisher = ask("Publisher (1-30 characters)", validate=validator.validate_publisher, optional=True)
    publish_time = ask("Publication date (YYYY-MM-DD)", validate=validator.validate_date, optional=True)
    stock = ask("Stock quantity (non-negative integer)", validate=validator.validate_stock)
    report(
        *book_service.add_book(
            title,
            book_id,
            author,
            category or None,
            publisher or None,
            publish_time or None,
            int(stock),
        )
    )


def update_book_flow():
    print_title("UPDATE BOOK")
    book_id = ask("Book ID to update", validate=validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error("Book not found.")
        return
    print_table([book.to_dict()], BOOK_COLUMNS)
    choice = choose(
        "SELECT FIELD TO UPDATE",
        [
            ("1", "t", "Title"),
            ("2", "a", "Author"),
            ("3", "c", "Category (Enter to clear)"),
            ("4", "p", "Publisher (Enter to clear)"),
            ("5", "d", "Publish date (Enter to clear)"),
            ("6", "s", "Stock quantity"),
            ("0", "x", "Cancel"),
        ],
    )
    fields = {
        "1": ("book_name", "New title", validator.validate_book_title, False),
        "2": ("auth", "New author", validator.validate_author, False),
        "3": ("category", "New category", validator.validate_category, True),
        "4": ("publisher", "New publisher", validator.validate_publisher, True),
        "5": ("publish_time", "New publication date (YYYY-MM-DD)", validator.validate_date, True),
        "6": ("num_storage", "New stock quantity", validator.validate_stock, False),
    }
    if choice == "0" or choice not in fields:
        print_info("Update cancelled.")
        return
    field, label, validate, optional = fields[choice]
    value = ask(label, validate=validate, optional=optional)
    report(*book_service.update_book(book_id, **{field: value}))


def delete_book_flow():
    print_title("DELETE BOOK")
    book_id = ask("Book ID to delete", validate=validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error("Book not found.")
        return
    if book_service.has_circulation_records(book_id):
        print_error("This book has circulation records and cannot be deleted.")
        return
    if not confirm(f"Permanently delete '{book.book_name}' (ID: {book_id})?"):
        print_info("Deletion cancelled.")
        return
    report(*book_service.delete_book(book_id))


def run_book_menu():
    if not auth_service.is_admin():
        print_error("Administrator privileges are required.")
        return
    while True:
        choice = choose(
            "BOOK MANAGEMENT",
            [
                ("1", "a", "Add a book"),
                ("2", "s", "Search books"),
                ("3", "e", "Update book information"),
                ("4", "d", "Delete a book"),
                ("5", "l", "List all books"),
                ("6", "t", "Book status and circulation"),
                ("0", "x", "Back to administrator menu"),
            ],
        )
        if choice == "0":
            return
        if choice == "1":
            run_guarded(add_book_flow)
        elif choice == "2":
            run_guarded(search_books_interactive)
        elif choice == "3":
            run_guarded(update_book_flow)
        elif choice == "4":
            run_guarded(delete_book_flow)
        elif choice == "5":
            run_guarded(list_all_books)
        elif choice == "6":
            run_guarded(show_book_status)
