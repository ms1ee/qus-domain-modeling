"""Book management (administrator) and book query screens (shared with regular users)."""
from cli.console import (
    ask_field,
    confirm,
    pause_screen,
    print_section,
    print_table,
    print_title,
    read_input,
    run_menu,
)
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from utils.validators import validator

BOOK_TABLE_COLUMNS = ["BookId", "BookName", "Auth", "Category", "Publisher",
                      "PublishTime", "NumStorage", "NumCanBorrow", "NumBookinged"]

BOOK_OPTIONS = [
    ("1", "ad", "Add a new book"),
    ("2", "up", "Update book information"),
    ("3", "de", "Delete a book"),
    ("4", "se", "Search books"),
    ("5", "li", "List all books"),
    ("6", "st", "Book status and circulation"),
]

SEARCH_OPTIONS = [
    ("1", "ti", "Fuzzy search by title"),
    ("2", "au", "Exact search by author"),
    ("3", "ca", "Search by category"),
    ("4", "id", "Exact search by book ID"),
    ("5", "pu", "Search by publisher"),
]

SEARCH_LABELS = {
    "ti": "Title keyword (partial match)",
    "au": "Author name (exact)",
    "ca": "Category (exact)",
    "id": "Book ID (exact)",
    "pu": "Publisher (exact)",
}


def _require_admin():
    if not auth_service.require_admin():
        print("  Permission denied: administrator access is required.")
        return False
    return True


def _keyword_check(value):
    return validator.validate_text(value, "Search keyword", 50)


def _do_search(kind):
    keyword = ask_field(SEARCH_LABELS[kind], _keyword_check)
    if kind == "ti":
        rows = book_service.search_by_title(keyword)
    elif kind == "au":
        rows = book_service.search_by_author(keyword)
    elif kind == "ca":
        rows = book_service.search_by_category(keyword)
    elif kind == "id":
        row = book_service.search_by_book_id(keyword)
        rows = [row] if row else []
    else:
        rows = book_service.search_by_publisher(keyword)
    print_section(f"Search results ({len(rows)} found)")
    print_table(rows, BOOK_TABLE_COLUMNS)


def search_books_menu():
    handlers = {
        "1": lambda: _do_search("ti"),
        "2": lambda: _do_search("au"),
        "3": lambda: _do_search("ca"),
        "4": lambda: _do_search("id"),
        "5": lambda: _do_search("pu"),
    }
    run_menu("BOOK SEARCH", SEARCH_OPTIONS, handlers, back_label="Back")


def book_status_flow():
    bid = ask_field("Book ID", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print(f"  Book ID '{bid}' does not exist.")
        return
    print_section("Book details")
    for key in BOOK_TABLE_COLUMNS:
        print(f"  {key:<14}: {'' if book.get(key) is None else book.get(key)}")
    circulation = borrow_service.get_book_circulation(bid)
    print_section(f"Current borrowers ({len(circulation['borrowers'])})")
    print_table(circulation["borrowers"], ["StudentId", "BorrowTime", "DueDate", "Status"])
    print_section(f"Reservation queue ({len(circulation['queue'])})")
    print_table(circulation["queue"], ["BookingState", "StudentId", "BorrowTime"])


def _add_book_flow():
    if not _require_admin():
        return
    print_title("ADD NEW BOOK")
    print("  Note: book IDs may repeat for other editions; an existing ID adds copies.")
    name = ask_field("Book title (1-30 characters)", validator.validate_book_title)
    bid = ask_field("Book ID (letters, digits, hyphens; max 30)", validator.validate_book_id)
    author = ask_field("Author (1-20 characters)", validator.validate_author)
    category = ask_field("Category (optional, max 10)", validator.validate_category, optional=True)
    publisher = ask_field("Publisher (optional, max 30)", validator.validate_publisher, optional=True)
    publish_time = ask_field("Publication date YYYY-MM-DD (optional)",
                             validator.validate_optional_date, optional=True)
    stock = ask_field("Stock quantity (non-negative integer)", validator.validate_non_negative_int)
    ok, message = book_service.add_book(name, bid, author, category or None,
                                        publisher or None, publish_time or None, int(stock))
    print(f"  {message}")


def _update_book_flow():
    if not _require_admin():
        return
    bid = ask_field("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print(f"  Book ID '{bid}' does not exist.")
        return
    print_table([book], BOOK_TABLE_COLUMNS)
    print("  Fields: [1] title  [2] author  [3] category  [4] publisher  "
          "[5] publication date  [6] stock quantity  [0] cancel")
    field_choice = read_input("Select field number: ")
    if field_choice == "1":
        value = ask_field("New book title", validator.validate_book_title)
        key = "book_name"
    elif field_choice == "2":
        value = ask_field("New author", validator.validate_author)
        key = "auth"
    elif field_choice == "3":
        value = ask_field("New category (empty to clear)", validator.validate_category, optional=True)
        key = "category"
    elif field_choice == "4":
        value = ask_field("New publisher (empty to clear)", validator.validate_publisher, optional=True)
        key = "publisher"
    elif field_choice == "5":
        value = ask_field("New publication date YYYY-MM-DD (empty to clear)",
                          validator.validate_optional_date, optional=True)
        key = "publish_time"
    elif field_choice == "6":
        value = ask_field("New stock quantity", validator.validate_non_negative_int)
        key = "num_storage"
    else:
        print("  Update cancelled.")
        return
    ok, message = book_service.update_book(bid, {key: value})
    print(f"  {message}")


def _delete_book_flow():
    if not _require_admin():
        return
    bid = ask_field("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print(f"  Book ID '{bid}' does not exist.")
        return
    if not confirm(f"Delete '{book['BookName']}' (ID: {bid})? This cannot be undone"):
        print("  Deletion cancelled.")
        return
    ok, message = book_service.delete_book(bid)
    print(f"  {message}")


def _list_books_flow():
    print_section("All books")
    print_table(book_service.get_all_books(), BOOK_TABLE_COLUMNS)


def run_book_menu():
    if not _require_admin():
        return
    handlers = {
        "1": _add_book_flow,
        "2": _update_book_flow,
        "3": _delete_book_flow,
        "4": search_books_menu,
        "5": _list_books_flow,
        "6": book_status_flow,
    }
    run_menu("BOOK MANAGEMENT", BOOK_OPTIONS, handlers)
