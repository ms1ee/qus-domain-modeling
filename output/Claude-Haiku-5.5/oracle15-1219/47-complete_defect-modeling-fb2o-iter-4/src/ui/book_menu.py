"""Book search, status queries and administrator book management."""
from services.book_service import book_service
from services.data_io_service import data_io_service
from services.query_service import query_service
from ui.console import (
    Menu,
    admin_only,
    ask_value,
    confirm,
    print_error,
    print_info,
    print_result,
    print_section,
    print_table,
    prompt,
)
from ui.help import show_help_menu
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID", 16),
    ("BookName", "Title", 24),
    ("Author", "Author", 12),
    ("Category", "Category", 10),
    ("Publisher", "Publisher", 16),
    ("PublishTime", "Pub. date", 10),
    ("NumStorage", "Stock", 6),
    ("NumCanBorrow", "Available", 9),
    ("NumBookinged", "Reserved", 8),
]

LOAN_COLUMNS = [
    ("StudentId", "Student ID", 14),
    ("UserName", "Name", 12),
    ("BorrowTime", "Borrowed", 12),
    ("DueDate", "Due date", 12),
    ("Status", "Status", 10),
]

RESERVATION_COLUMNS = [
    ("BookingState", "Queue", 7),
    ("StudentId", "Student ID", 14),
    ("UserName", "Name", 12),
]


def book_to_row(book):
    return {
        "BookId": book.bookId,
        "BookName": book.bookName,
        "Author": book.author,
        "Category": book.category,
        "Publisher": book.publisher,
        "PublishTime": book.publishTime,
        "NumStorage": book.numStorage,
        "NumCanBorrow": book.numCanBorrow,
        "NumBookinged": book.numBookinged,
    }


def search_books_flow():
    """Multi-condition book search (fuzzy title, exact author/category/ID/publisher)."""
    print_section("BOOK SEARCH (leave a field blank to skip it)")
    title = ask_value("Title keyword (fuzzy match): ", validator.validate_book_name, optional=True)
    author = ask_value("Author (exact match): ", validator.validate_author, optional=True)
    category = ask_value("Category (exact match): ", validator.validate_category, optional=True)
    book_id = ask_value("Book ID (exact match): ", validator.validate_book_id, optional=True)
    publisher = ask_value("Publisher (exact match): ", validator.validate_publisher, optional=True)
    if all(value is None for value in (title, author, category, book_id, publisher)):
        print_info("No conditions given; listing all books.")
    results = book_service.search_books(
        title=title, author=author, category=category, book_id=book_id, publisher=publisher
    )
    print_info(f"{len(results)} book(s) found.")
    print_table([book_to_row(book) for book in results], BOOK_COLUMNS)


def book_status_flow():
    """Show book details and circulation status."""
    book_id = ask_value("Book ID: ", validator.validate_book_id)
    status = query_service.get_book_status(book_id)
    if status is None:
        print_error("Book not found.")
        return
    book = status["book"]
    print_section("BOOK DETAILS")
    print(f"  Title        : {book.bookName}")
    print(f"  Book ID      : {book.bookId}")
    print(f"  Author       : {book.author}")
    print(f"  Category     : {book.category or '-'}")
    print(f"  Publisher    : {book.publisher or '-'}")
    print(f"  Publish date : {book.publishTime or '-'}")
    print(f"  Stock        : {book.numStorage}")
    print(f"  Available    : {book.numCanBorrow}")
    print(f"  Reserved     : {book.numBookinged}")
    print(f"  Total circulations: {status['total_circulations']}")
    print_section("ACTIVE LOANS")
    print_table(status["active_loans"], LOAN_COLUMNS)
    print_section("RESERVATION QUEUE")
    print_table(status["reservations"], RESERVATION_COLUMNS)


@admin_only
def add_book_flow():
    print_section("ADD BOOK (all 7 items)")
    book_name = ask_value("Book title (1-30 characters): ", validator.validate_book_name)
    book_id = ask_value("Book ID (ISBN recommended, 1-30 characters): ", validator.validate_book_id)
    author = ask_value("Author (1-20 characters): ", validator.validate_author)
    category = ask_value("Category (optional, max 10 characters): ", validator.validate_category, optional=True)
    publisher = ask_value("Publisher (optional, max 30 characters): ", validator.validate_publisher, optional=True)
    publish_time = ask_value("Publication date (optional, YYYY-MM-DD): ", validator.validate_date, optional=True)
    stock = ask_value("Stock quantity (non-negative integer): ", validator.validate_stock)
    print_result(
        book_service.add_book(book_name, book_id, author, category, publisher, publish_time, int(stock))
    )


@admin_only
def update_book_flow():
    book_id = ask_value("Book ID to update: ", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error("Book not found.")
        return
    print_info("Leave a field blank to keep its current value.")
    book_name = ask_value(f"Title [{book.bookName}]: ", validator.validate_book_name, optional=True)
    author = ask_value(f"Author [{book.author}]: ", validator.validate_author, optional=True)
    category = ask_value(f"Category [{book.category or '-'}]: ", validator.validate_category, optional=True)
    publisher = ask_value(f"Publisher [{book.publisher or '-'}]: ", validator.validate_publisher, optional=True)
    publish_time = ask_value(
        f"Publication date [{book.publishTime or '-'}]: ", validator.validate_date, optional=True
    )
    stock = ask_value(f"Stock quantity [{book.numStorage}]: ", validator.validate_stock, optional=True)
    print_result(
        book_service.update_book(
            book_id,
            book_name=book_name,
            author=author,
            category=category,
            publisher=publisher,
            publish_time=publish_time,
            num_storage=int(stock) if stock is not None else None,
        )
    )


@admin_only
def delete_book_flow():
    book_id = ask_value("Book ID to delete: ", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error("Book not found.")
        return
    if not confirm(f"Permanently delete '{book.bookName}' (ID {book.bookId})? This cannot be undone"):
        print_info("Deletion cancelled.")
        return
    print_result(book_service.delete_book(book_id))


@admin_only
def list_books_flow():
    print_table([book_to_row(book) for book in book_service.get_all_books()], BOOK_COLUMNS)


@admin_only
def import_books_flow():
    path = prompt("Path to a .json or .csv file: ")
    if not path:
        print_error("File path cannot be empty.")
        return
    print_result(data_io_service.import_books(path))


@admin_only
def export_books_flow():
    print_result(data_io_service.export_books_json())


@admin_only
def run_book_management():
    Menu(
        "BOOK MANAGEMENT",
        [
            ("1", "ad", "Add book", add_book_flow),
            ("2", "up", "Update book information", update_book_flow),
            ("3", "dl", "Delete book", delete_book_flow),
            ("4", "sr", "Search books", search_books_flow),
            ("5", "ls", "List all books", list_books_flow),
            ("6", "st", "Book status details", book_status_flow),
            ("7", "im", "Import books (JSON/CSV)", import_books_flow),
            ("8", "ex", "Export books (JSON)", export_books_flow),
        ],
        help_callback=show_help_menu,
        back_label="Back to administrator menu",
    ).run()
