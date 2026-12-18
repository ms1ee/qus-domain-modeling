"""Book management menu and reusable book display/search helpers."""
from cli.console import (Menu, MenuItem, ask, confirm, print_error, print_info, print_table,
                         prompt, show_result, print_header)
from cli.permissions import require_admin
from services.book_service import book_service
from services.borrow_service import borrow_service
from utils.validators import validator

BOOK_TABLE_HEADERS = ["Book ID", "Title", "Author", "Category", "Publisher", "Stock", "Available", "Reserved"]

SEARCH_MODES = [
    ("1", "title", "Title (fuzzy match)"),
    ("2", "author", "Author (exact)"),
    ("3", "category", "Category (exact)"),
    ("4", "book_id", "Book ID (exact)"),
    ("5", "publisher", "Publisher (exact)"),
]


def book_rows(books):
    return [[b["BookId"], b["BookName"], b["Auth"], b["Category"], b["Publisher"],
             b["NumStorage"], b["NumCanBorrow"], b["NumBookinged"]] for b in books]


def print_book_details(book):
    fields = [("Book ID", "BookId"), ("Title", "BookName"), ("Author", "Auth"), ("Category", "Category"),
              ("Publisher", "Publisher"), ("Publication date", "PublishTime"), ("Stock", "NumStorage"),
              ("Available", "NumCanBorrow"), ("Reserved", "NumBookinged")]
    for label, key in fields:
        value = book.get(key)
        print(f"  {label:<17}: {'-' if value in (None, '') else value}")


def search_books_interactive():
    """Interactive multi-condition search. Results are printed as a table."""
    print_header("Search Books")
    for key, _, label in SEARCH_MODES:
        print(f"  [{key}] {label}")
    print("  [0] Back")
    choice = prompt("Select search type: ")
    if choice in ("", "0"):
        return None
    mode = next((m for m in SEARCH_MODES if m[0] == choice), None)
    if mode is None:
        print_error("Invalid search type.")
        return None
    keyword = ask("Keyword", validator.validate_keyword)
    if keyword is None:
        return None
    results = book_service.search_books(mode[1], keyword)
    print_table(BOOK_TABLE_HEADERS, book_rows(results))
    print_info(f"{len(results)} book(s) found.")
    return None


class BookMenu:
    def __init__(self):
        self.menu = Menu("Book Management", [
            MenuItem("1", "a", "Add a new book", self.add_book),
            MenuItem("2", "u", "Update book information", self.update_book),
            MenuItem("3", "d", "Delete a book", self.delete_book),
            MenuItem("4", "s", "Search books", search_books_interactive),
            MenuItem("5", "l", "List all books", self.list_books),
            MenuItem("6", "t", "Book status & circulation", self.book_status),
            MenuItem("0", "q", "Back to administrator menu", None),
        ])

    def run(self):
        if not require_admin():
            return
        self.menu.run()

    def add_book(self):
        print_header("Add a New Book")
        book_id = ask("Book ID (ISBN recommended)", validator.validate_book_id)
        if book_id is None:
            return None
        if book_service.get_book_by_id(book_id) is not None:
            print_error(f"A book with ID '{book_id}' already exists.")
            return None
        title = ask("Book title", validator.validate_book_title)
        if title is None:
            return None
        author = ask("Author", validator.validate_author)
        if author is None:
            return None
        category = ask("Category (optional)", validator.validate_category, optional=True)
        if category is None:
            return None
        publisher = ask("Publisher (optional)", validator.validate_publisher, optional=True)
        if publisher is None:
            return None
        publish_time = ask("Publication date YYYY-MM-DD (optional)", validator.validate_optional_date, optional=True)
        if publish_time is None:
            return None
        stock = ask("Stock quantity", validator.validate_stock)
        if stock is None:
            return None
        show_result(book_service.add_book(title, book_id, author, category or None, publisher or None,
                                          publish_time or None, validator.parse_int(stock)))
        return None

    def update_book(self):
        book_id = ask("Book ID to update", validator.validate_book_id)
        if book_id is None:
            return None
        book = book_service.get_book_by_id(book_id)
        if book is None:
            print_error("Book not found.")
            return None
        print_book_details(book)
        fields = {
            "1": ("book_name", "Book title", validator.validate_book_title, False),
            "2": ("auth", "Author", validator.validate_author, False),
            "3": ("category", "Category", validator.validate_category, True),
            "4": ("publisher", "Publisher", validator.validate_publisher, True),
            "5": ("publish_time", "Publication date", validator.validate_optional_date, True),
            "6": ("num_storage", "Stock quantity", validator.validate_stock, False),
        }
        print("  [1] Title  [2] Author  [3] Category  [4] Publisher  [5] Publication date  [6] Stock  [0] Cancel")
        choice = prompt("Choose the field to update: ")
        if choice in ("", "0"):
            return None
        if choice not in fields:
            print_error("Invalid field selection.")
            return None
        key, label, validate_fn, optional = fields[choice]
        value = ask(f"New {label}", validate_fn, optional=optional)
        if value is None:
            return None
        if key == "num_storage":
            value = validator.parse_int(value)
        show_result(book_service.update_book(book_id, **{key: value}))
        return None

    def delete_book(self):
        book_id = ask("Book ID to delete", validator.validate_book_id)
        if book_id is None:
            return None
        book = book_service.get_book_by_id(book_id)
        if book is None:
            print_error("Book not found.")
            return None
        print_book_details(book)
        if not confirm("Permanently delete this book? This cannot be undone"):
            print_info("Deletion cancelled.")
            return None
        show_result(book_service.delete_book(book_id))
        return None

    def list_books(self):
        books = book_service.get_all_books()
        print_table(BOOK_TABLE_HEADERS, book_rows(books))
        print_info(f"{len(books)} book(s) in the catalogue.")
        return None

    def book_status(self):
        book_id = ask("Book ID", validator.validate_book_id)
        if book_id is None:
            return None
        status = borrow_service.get_book_status(book_id)
        if status is None:
            print_error("Book not found.")
            return None
        print_book_details(status["book"])
        print("\nCurrent loans:")
        print_table(["Student ID", "Name", "Borrowed", "Due", "Overdue"],
                    [[l["StudentId"], l["Name"], l["BorrowTime"], l["DueDate"],
                      "YES" if l["Overdue"] else "no"] for l in status["loans"]])
        print("\nReservation queue:")
        print_table(["Queue No.", "Student ID", "Name"],
                    [[r["QueueNumber"], r["StudentId"], r["Name"]] for r in status["reservations"]])
        return None
