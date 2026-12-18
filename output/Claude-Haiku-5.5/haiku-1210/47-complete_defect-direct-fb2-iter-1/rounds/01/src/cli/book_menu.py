"""Book management (administrator) and book search/status screens (all users)."""
from cli.console import (
    ask,
    ask_int,
    ask_update,
    confirm,
    format_loans,
    guarded,
    print_header,
    print_result,
    print_section,
    print_table,
    require_admin,
    show_menu,
)
from services.book_service import book_service
from services.data_io_service import data_io_service
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID", 14),
    ("BookName", "Title", 24),
    ("Auth", "Author", 14),
    ("Category", "Category", 10),
    ("Publisher", "Publisher", 16),
    ("PublishTime", "Published", 11),
    ("NumStorage", "Stock", 6),
    ("NumCanBorrow", "Available", 9),
    ("NumBookinged", "Reserved", 9),
]

LOAN_STATUS_COLUMNS = [
    ("StudentId", "Student ID", 12),
    ("Name", "Name", 10),
    ("BorrowTime", "Borrowed", 11),
    ("DueDate", "Due", 11),
    ("OverdueText", "Overdue", 8),
]
QUEUE_COLUMNS = [
    ("QueueNumber", "Queue #", 8),
    ("StudentId", "Student ID", 12),
    ("Name", "Name", 10),
    ("RequestDate", "Requested", 11),
]

ADMIN_BOOK_OPTIONS = [
    ("add", "a", "Add a new book"),
    ("update", "u", "Update book information"),
    ("delete", "d", "Delete a book"),
    ("search", "s", "Search books (multi-condition)"),
    ("list", "l", "List all books"),
    ("detail", "v", "View book details and circulation status"),
    ("import", "i", "Import books from JSON/CSV"),
    ("export", "x", "Export books to JSON"),
]


def show_books(books):
    print_table(books, BOOK_COLUMNS)


def show_book_detail(book):
    print_section(f"Book details: {book.get('BookId')}")
    fields = [
        ("Title", "BookName"), ("Book ID", "BookId"), ("Author", "Auth"),
        ("Category", "Category"), ("Publisher", "Publisher"), ("Publication date", "PublishTime"),
        ("Stock quantity", "NumStorage"), ("Available to borrow", "NumCanBorrow"),
        ("Reservations", "NumBookinged"),
    ]
    for label, key in fields:
        value = book.get(key)
        print(f"  {label:<20}: {'-' if value in (None, '') else value}")


@guarded
def search_books_flow():
    print_header("SEARCH BOOKS")
    print("  Fill in one or more conditions. Press Enter to skip a condition.")
    title = ask("Title keyword (fuzzy match)", validator.validate_book_name, optional=True)
    author = ask("Author (exact)", validator.validate_author, optional=True)
    category = ask("Category (exact)", validator.validate_category, optional=True)
    book_id = ask("Book ID (exact)", validator.validate_book_id, optional=True)
    publisher = ask("Publisher (exact)", validator.validate_publisher, optional=True)
    if not any((title, author, category, book_id, publisher)):
        print("  Error: enter at least one search condition.")
        return
    results = book_service.search_books(title=title, author=author, category=category,
                                        book_id=book_id, publisher=publisher)
    print(f"\n  {len(results)} book(s) found.")
    show_books(results)


@guarded
def book_status_flow():
    print_header("BOOK STATUS")
    book_id = ask("Book ID", validator.validate_book_id)
    status = book_service.get_book_status(book_id)
    if status is None:
        print("  Error: book not found.")
        return
    show_book_detail(status["book"])
    print_section("Current loans")
    print_table(format_loans(status["loans"]), LOAN_STATUS_COLUMNS)
    print_section("Reservation queue")
    print_table(status["reservations"], QUEUE_COLUMNS)


@guarded
def add_book_action():
    if not require_admin():
        return
    print_header("ADD A NEW BOOK")
    title = ask("Title (1-30 characters)", validator.validate_book_name)
    book_id = ask("Book ID (letters, digits, '-' or '_', max 30)", validator.validate_book_id)
    author = ask("Author (1-20 characters)", validator.validate_author)
    category = ask("Category (max 10 characters)", validator.validate_category, optional=True)
    publisher = ask("Publisher (max 30 characters)", validator.validate_publisher, optional=True)
    publish_time = ask("Publication date (YYYY-MM-DD)", validator.validate_optional_date, optional=True)
    stock = ask_int("Stock quantity (non-negative)", 0)
    ok, message = book_service.add_book(title, book_id, author, category, publisher, publish_time, stock)
    print_result(ok, message)


@guarded
def update_book_action():
    if not require_admin():
        return
    book_id = ask("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  Error: book not found.")
        return
    show_book_detail(book)
    print("  Press Enter to keep a value. Type '-' to clear an optional field.")
    title = ask_update("Title", validator.validate_book_name)
    author = ask_update("Author", validator.validate_author)
    category = ask_update("Category", validator.validate_category, allow_clear=True)
    publisher = ask_update("Publisher", validator.validate_publisher, allow_clear=True)
    publish_time = ask_update("Publication date (YYYY-MM-DD)", validator.validate_optional_date, allow_clear=True)
    stock_text = ask_update("Stock quantity", validator.validate_quantity)
    ok, message = book_service.update_book(
        book_id,
        book_name=title,
        auth=author,
        category=category,
        publisher=publisher,
        publish_time=publish_time,
        num_storage=stock_text,
    )
    print_result(ok, message)


@guarded
def delete_book_action():
    if not require_admin():
        return
    book_id = ask("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  Error: book not found.")
        return
    show_book_detail(book)
    if not confirm(f"Permanently delete '{book['BookName']}' and its circulation records?"):
        print("  Deletion cancelled.")
        return
    ok, message = book_service.delete_book(book["BookId"])
    print_result(ok, message)


@guarded
def list_books_action():
    print_section("All books")
    show_books(book_service.get_all_books())


@guarded
def import_books_action():
    if not require_admin():
        return
    path = ask("Path to a JSON or CSV file").strip('"')
    ok, message = data_io_service.import_books(path)
    print_result(ok, message)


@guarded
def export_books_action():
    if not require_admin():
        return
    path = ask("Output file path (optional, Enter for default)", optional=True)
    result = data_io_service.export_books_json(path)
    if result:
        print_result(True, f"Books exported to {result}")
    else:
        print_result(False, "Export failed. Check the path and permissions.")


def run_book_management(back_label="Back to administrator menu"):
    """Book management menu for administrators."""
    if not require_admin():
        return
    actions = {
        "add": add_book_action,
        "update": update_book_action,
        "delete": delete_book_action,
        "search": search_books_flow,
        "list": list_books_action,
        "detail": book_status_flow,
        "import": import_books_action,
        "export": export_books_action,
    }
    while True:
        choice = show_menu("BOOK MANAGEMENT", ADMIN_BOOK_OPTIONS, back_label=back_label)
        if choice == "back":
            return
        action = actions.get(choice)
        if action is not None:
            action()
