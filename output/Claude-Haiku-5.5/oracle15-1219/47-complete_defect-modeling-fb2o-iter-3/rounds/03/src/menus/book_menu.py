"""Book management (administrators) plus search and status functions shared with users."""
from menus.base_menu import (
    ask, ask_change, confirm, pause, print_header, print_result, print_table, read_line, run_menu,
)
from services.auth_service import auth_service
from services.book_service import book_service
from services.query_service import query_service
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"), ("Category", "Category"),
    ("Publisher", "Publisher"), ("NumStorage", "Stock"), ("NumCanBorrow", "Available"),
    ("NumBookinged", "Reserved"),
]


def _require_admin():
    if not auth_service.is_admin():
        print("  [X] Administrator privileges are required.")
        pause()
        return False
    return True


def add_book_action():
    if not _require_admin():
        return
    print_header("ADD BOOK")
    title = ask("Book title (1-30 characters)", validator.validate_book_title)
    if title is None:
        return
    book_id = ask("Book ID (ISBN recommended, max 30)", validator.validate_book_id)
    if book_id is None:
        return
    author = ask("Author (1-20 characters)", validator.validate_author)
    if author is None:
        return
    category = ask("Category (optional, max 10)", validator.validate_category, optional=True)
    if category is None:
        return
    publisher = ask("Publisher (optional, max 30)", validator.validate_publisher, optional=True)
    if publisher is None:
        return
    publish_time = ask("Publication date (YYYY-MM-DD, optional)", validator.validate_optional_date, optional=True)
    if publish_time is None:
        return
    stock = ask("Stock quantity (non-negative integer)", validator.validate_stock)
    if stock is None:
        return
    print_result(*book_service.add_book(title, book_id, author, category or None,
                                        publisher or None, publish_time or None, stock))
    pause()


def update_book_action():
    if not _require_admin():
        return
    book_id = ask("Book ID to update", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_result(False, "Book not found.")
        pause()
        return
    print(f"  Editing '{book['BookName']}' ({book['BookId']}). Press Enter to keep a value.")
    changes = {
        "book_name": ask_change("Title", book["BookName"], validator.validate_book_title),
        "auth": ask_change("Author", book["Auth"], validator.validate_author),
        "category": ask_change("Category", book["Category"], validator.validate_category, clearable=True),
        "publisher": ask_change("Publisher", book["Publisher"], validator.validate_publisher, clearable=True),
        "publish_time": ask_change("Publication date", book["PublishTime"],
                                   validator.validate_optional_date, clearable=True),
        "num_storage": ask_change("Stock quantity", book["NumStorage"], validator.validate_stock),
    }
    if all(value is None for value in changes.values()):
        print_result(False, "No changes were made.")
        pause()
        return
    print_result(*book_service.update_book(book_id, **changes))
    pause()


def delete_book_action():
    if not _require_admin():
        return
    book_id = ask("Book ID to delete", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_result(False, "Book not found.")
        pause()
        return
    if not confirm(f"Delete '{book['BookName']}' ({book['BookId']})? This cannot be undone."):
        print("  Deletion cancelled.")
        pause()
        return
    print_result(*book_service.delete_book(book_id))
    pause()


def list_books_action():
    books = book_service.get_all_books()
    print_header(f"ALL BOOKS ({len(books)})")
    print_table(books, BOOK_COLUMNS)
    pause()


def search_books_action():
    print_header("SEARCH BOOKS")
    print("  Fill in one or more conditions; leave blank to skip. Title is a partial match.")
    title = ask("Title keyword", validator.validate_book_title, optional=True)
    if title is None:
        return
    author = ask("Author (exact)", validator.validate_author, optional=True)
    if author is None:
        return
    category = ask("Category (exact)", validator.validate_category, optional=True)
    if category is None:
        return
    publisher = ask("Publisher (exact)", validator.validate_publisher, optional=True)
    if publisher is None:
        return
    book_id = ask("Book ID (exact)", validator.validate_book_id, optional=True)
    if book_id is None:
        return
    if not any([title, author, category, publisher, book_id]):
        print_result(False, "Please enter at least one search condition.")
        pause()
        return
    results = query_service.search_books(title=title, author=author, category=category,
                                         book_id=book_id, publisher=publisher)
    print_header(f"SEARCH RESULTS ({len(results)})")
    print_table(results, BOOK_COLUMNS)
    pause()


def book_status_action():
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    status = query_service.get_book_status(book_id)
    if status is None:
        print_result(False, "Book not found.")
        pause()
        return
    book = status["book"]
    print_header(f"BOOK STATUS - {book['BookName']}")
    print(f"  Book ID      : {book['BookId']}")
    print(f"  Author       : {book['Auth']}")
    print(f"  Category     : {book.get('Category') or '-'}")
    print(f"  Publisher    : {book.get('Publisher') or '-'}")
    print(f"  Publish date : {book.get('PublishTime') or '-'}")
    print(f"  On-shelf     : {book['NumStorage']}")
    print(f"  Available    : {book['NumCanBorrow']}")
    print(f"  Reserved     : {book['NumBookinged']}")
    print(f"\n  Current loans ({len(status['loans'])}):")
    print_table(status["loans"], [("StudentId", "Student ID"), ("BorrowTime", "Borrowed")])
    print(f"\n  Reservation queue ({len(status['reservations'])}):")
    print_table(status["reservations"], [("QueuePosition", "Queue #"), ("StudentId", "Student ID")])
    pause()


def run_book_menu():
    if not _require_admin():
        return
    run_menu(
        "BOOK MANAGEMENT",
        [
            ("a", "Add book", add_book_action),
            ("u", "Update book", update_book_action),
            ("d", "Delete book", delete_book_action),
            ("l", "List all books", list_books_action),
            ("s", "Search books", search_books_action),
            ("t", "Book status and circulation", book_status_action),
        ],
        back_label="Back to admin menu",
    )
