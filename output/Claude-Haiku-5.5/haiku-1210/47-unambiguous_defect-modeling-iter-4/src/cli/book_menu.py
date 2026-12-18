"""Book management (administrator) and book search/status (shared with regular users)."""
from dataclasses import asdict

from cli.menu import Menu, MenuOption
from cli.prompts import (
    ask,
    ask_int,
    ask_validated,
    confirm,
    print_header,
    print_result,
    print_table,
)
from services.book_service import book_service
from utils.validators import validator

BOOK_COLUMNS = [
    ("bookId", "Book ID"),
    ("bookName", "Title"),
    ("author", "Author"),
    ("category", "Category"),
    ("publisher", "Publisher"),
    ("publishTime", "Published"),
    ("numStorage", "Stock"),
    ("numCanBorrow", "Available"),
    ("numBooked", "Reserved"),
]

SEARCH_MODES = {
    "1": ("Title (fuzzy match)", "title"),
    "2": ("Author (exact match)", "author"),
    "3": ("Category (exact match)", "category"),
    "4": ("Book ID (exact match)", "book_id"),
    "5": ("Publisher (exact match)", "publisher"),
}


def _book_rows(books) -> list:
    return [asdict(book) for book in books]


def _optional(value):
    return value if value else None


def search_books_action():
    print_header("Book search")
    for key, (label, _) in SEARCH_MODES.items():
        print(f"  [{key}] {label}")
    choice = ask("Select search type: ")
    if choice not in SEARCH_MODES:
        print("Invalid search type.")
        return None
    label, field = SEARCH_MODES[choice]
    keyword = ask(f"Enter the {label.split(' (')[0].lower()} keyword: ")
    books = book_service.search_books(**{field: keyword})
    print_table(_book_rows(books), BOOK_COLUMNS)
    return None


def book_status_action():
    bid = ask_validated("Book ID: ", validator.validate_book_id)
    status = book_service.get_book_status(bid)
    if status is None:
        print("Book not found.")
        return None
    book = status["book"]
    print_header(f"Book status: {book.bookName}")
    print(f"Book ID: {book.bookId}   Author: {book.author}   Category: {book.category or '-'}")
    print(f"Publisher: {book.publisher or '-'}   Published: {book.publishTime or '-'}")
    print(f"Stock: {book.numStorage}   Available: {book.numCanBorrow}   Reservations: {book.numBooked}")
    print_header("Current loans")
    print_table(status["loans"], [("StudentId", "Student ID"), ("UserName", "Name"), ("BorrowTime", "Borrowed")])
    print_header("Reservation queue")
    print_table(status["queue"], [("BookingState", "Queue"), ("StudentId", "Student ID"), ("UserName", "Name")])
    return None


def list_books_action():
    print_table(_book_rows(book_service.get_all_books()), BOOK_COLUMNS)
    return None


def add_book_action():
    print_header("Add a new book")
    bid = ask_validated("Book ID (ISBN recommended, 1-30 characters): ", validator.validate_book_id)
    if book_service.get_book_by_id(bid) is not None:
        print_result(False, f"Book ID '{bid}' already exists. Use 'Update book' to change it.")
        return None
    title = ask_validated("Title (1-30 characters): ", validator.validate_book_name)
    author = ask_validated("Author (1-20 characters): ", validator.validate_author)
    category = ask_validated("Category (optional, max 10): ", validator.validate_category, allow_empty=True)
    publisher = ask_validated("Publisher (optional, max 30): ", validator.validate_publisher, allow_empty=True)
    publish_time = ask_validated(
        "Publication date (YYYY-MM-DD, optional): ", validator.validate_date, allow_empty=True
    )
    stock = ask_validated("Stock quantity (0 or more): ", validator.validate_stock)
    ok, message = book_service.add_book(
        book_name=title,
        book_id=bid,
        auth=author,
        category=_optional(category),
        publisher=_optional(publisher),
        publish_time=_optional(publish_time),
        num_storage=int(stock),
    )
    print_result(ok, message)
    return None


def update_book_action():
    print_header("Update book information")
    bid = ask_validated("Book ID: ", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("Book not found.")
        return None
    print(f"Current: title={book.bookName}, author={book.author}, category={book.category or '-'}, "
          f"publisher={book.publisher or '-'}, published={book.publishTime or '-'}, stock={book.numStorage}")
    print("Leave a field blank to keep its current value.")
    changes = {}
    title = ask_validated("New title: ", validator.validate_book_name, allow_empty=True)
    if title:
        changes["book_name"] = title
    author = ask_validated("New author: ", validator.validate_author, allow_empty=True)
    if author:
        changes["auth"] = author
    category = ask_validated("New category (use '-' to clear): ", validator.validate_category, allow_empty=True)
    if category:
        changes["category"] = "" if category == "-" else category
    publisher = ask_validated("New publisher (use '-' to clear): ", validator.validate_publisher, allow_empty=True)
    if publisher:
        changes["publisher"] = "" if publisher == "-" else publisher
    publish_time = ask_validated("New publication date (YYYY-MM-DD): ", validator.validate_date, allow_empty=True)
    if publish_time:
        changes["publish_time"] = publish_time
    stock = ask_validated("New stock quantity: ", validator.validate_stock, allow_empty=True)
    if stock:
        changes["num_storage"] = int(stock)
    if not changes:
        print("No changes were entered.")
        return None
    ok, message = book_service.update_book(bid, **changes)
    print_result(ok, message)
    return None


def delete_book_action():
    print_header("Delete a book")
    bid = ask_validated("Book ID: ", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("Book not found.")
        return None
    if not confirm(f"Delete book '{book.bookName}' ({bid})? This cannot be undone."):
        print("Deletion cancelled.")
        return None
    ok, message = book_service.delete_book(bid)
    print_result(ok, message)
    return None


def make_book_menu() -> Menu:
    return Menu(
        "Book Management",
        [
            MenuOption("1", "a", "Add a new book", add_book_action),
            MenuOption("2", "u", "Update book information", update_book_action),
            MenuOption("3", "d", "Delete a book", delete_book_action),
            MenuOption("4", "s", "Search books", search_books_action),
            MenuOption("5", "t", "Book status and circulation", book_status_action),
            MenuOption("6", "l", "List all books", list_books_action),
        ],
        required_role="admin",
    )
