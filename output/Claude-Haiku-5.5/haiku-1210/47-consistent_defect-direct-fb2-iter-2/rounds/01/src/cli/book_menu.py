"""Book search, book status and administrator book management."""
from cli.console import (
    MenuOption, admin_only, ask, collect_fields, confirm, print_rows, run_menu, show_result,
)
from services.book_service import book_service
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID", 14), ("BookName", "Title", 26), ("Auth", "Author", 14),
    ("Category", "Category", 10), ("Publisher", "Publisher", 16),
    ("NumCanBorrow", "Avail", 6), ("NumStorage", "Stock", 6), ("NumBookinged", "Queue", 6),
]
LOAN_COLUMNS = [
    ("StudentId", "Student ID", 12), ("Name", "Name", 12), ("BorrowTime", "Borrowed", 11),
    ("DueDate", "Due", 11), ("Status", "Status", 9),
]
QUEUE_COLUMNS = [
    ("QueueNo", "Queue #", 8), ("StudentId", "Student ID", 12),
    ("Name", "Name", 12), ("ReservedOn", "Reserved on", 11),
]


def _show_books(books):
    print(f"{len(books)} book(s) found.")
    print_rows(books, BOOK_COLUMNS)


def _search_title():
    keyword = ask("Title keyword (partial match)", validator.validate_search_keyword)
    if keyword is not None:
        _show_books(book_service.search_by_title(keyword))


def _search_author():
    author = ask("Author name (exact match)", validator.validate_author)
    if author is not None:
        _show_books(book_service.search_by_author(author))


def _search_category():
    category = ask("Category (exact match)", validator.validate_category)
    if category is not None:
        _show_books(book_service.search_by_category(category))


def _search_id():
    book_id = ask("Book ID (exact match)", validator.validate_book_id)
    if book_id is not None:
        _show_books(book_service.search_by_id(book_id))


def _search_publisher():
    publisher = ask("Publisher (exact match)", validator.validate_publisher)
    if publisher is not None:
        _show_books(book_service.search_by_publisher(publisher))


def _list_all():
    _show_books(book_service.get_all_books())


def book_status_flow():
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    status = book_service.get_book_status(book_id)
    if status is None:
        show_result(False, "Book not found.")
        return
    book = status["book"]
    print(f"\nTitle     : {book['BookName']}")
    print(f"Book ID   : {book['BookId']}")
    print(f"Author    : {book['Auth']}")
    print(f"Category  : {book['Category'] or '-'}")
    print(f"Publisher : {book['Publisher'] or '-'}")
    print(f"Published : {book['PublishTime'] or '-'}")
    print(f"Stock     : {book['NumStorage']}   Available: {book['NumCanBorrow']}   "
          f"On loan: {status['on_loan']}   Reserved: {status['reserved']}")
    print("\nCurrent loans:")
    print_rows(status["loans"], LOAN_COLUMNS)
    print("\nReservation queue:")
    print_rows(status["reservations"], QUEUE_COLUMNS)


def query_books_menu():
    run_menu(
        "Book Query",
        [
            MenuOption("Fuzzy search by title", _search_title, "t"),
            MenuOption("Exact search by author", _search_author, "a"),
            MenuOption("Filter by category", _search_category, "c"),
            MenuOption("Exact search by book ID", _search_id, "i"),
            MenuOption("Search by publisher", _search_publisher, "p"),
            MenuOption("Book status and circulation", book_status_flow, "s"),
            MenuOption("List all books", _list_all, "l"),
        ],
        back_label="Back",
        back_shortcut="b",
    )


@admin_only
def add_book_flow():
    values = collect_fields([
        ("title", "Book title (1-30 characters)", validator.validate_book_name),
        ("book_id", "Book ID (1-30 characters, ISBN recommended)", validator.validate_book_id),
        ("author", "Author (1-20 characters)", validator.validate_author),
        ("category", "Category (optional, up to 10 characters)", validator.validate_category, True),
        ("publisher", "Publisher (optional, up to 30 characters)", validator.validate_publisher, True),
        ("publish_time", "Publication date (YYYY-MM-DD, optional)", validator.validate_optional_date, True),
        ("stock", "Stock quantity (non-negative integer)", validator.validate_non_negative_int),
    ])
    if values is None:
        return
    ok, msg = book_service.add_book(
        values["title"], values["book_id"], values["author"],
        values["category"] or None, values["publisher"] or None,
        values["publish_time"] or None, int(values["stock"]),
    )
    show_result(ok, msg)


@admin_only
def update_book_flow():
    book_id = ask("Book ID to update", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        show_result(False, "Book not found.")
        return
    print("Current record:")
    print_rows([book], BOOK_COLUMNS)
    print("Press Enter to keep the current value.")
    values = collect_fields([
        ("book_name", "New title", validator.validate_book_name, True),
        ("auth", "New author", validator.validate_author, True),
        ("category", "New category", validator.validate_category, True),
        ("publisher", "New publisher", validator.validate_publisher, True),
        ("publish_time", "New publication date (YYYY-MM-DD)", validator.validate_optional_date, True),
        ("num_storage", "New stock quantity", validator.validate_non_negative_int, True),
    ])
    if values is None:
        return
    changes = {key: value for key, value in values.items() if value}
    if not changes:
        print("No changes entered.")
        return
    ok, msg = book_service.update_book(book_id, **changes)
    show_result(ok, msg)


@admin_only
def delete_book_flow():
    book_id = ask("Book ID to delete", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        show_result(False, "Book not found.")
        return
    print(f"You are about to delete '{book['BookName']}' (ID: {book_id}).")
    if not confirm("This cannot be undone."):
        print("Deletion cancelled.")
        return
    ok, msg = book_service.delete_book(book_id)
    show_result(ok, msg)


@admin_only
def book_admin_menu():
    run_menu(
        "Book Management",
        [
            MenuOption("Add a book", add_book_flow, "a"),
            MenuOption("Update book information", update_book_flow, "u"),
            MenuOption("Delete a book", delete_book_flow, "d"),
            MenuOption("Query books and status", query_books_menu, "s"),
        ],
        back_label="Back",
        back_shortcut="b",
    )
