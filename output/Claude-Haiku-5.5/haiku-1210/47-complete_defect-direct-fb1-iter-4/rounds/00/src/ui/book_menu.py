"""Book management (administrator) and book search screens."""

from services.book_service import book_service
from ui.console import ask, choose, confirm, non_empty, pause, print_table, print_title
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID"),
    ("BookName", "Title"),
    ("Auth", "Author"),
    ("Category", "Category"),
    ("Publisher", "Publisher"),
    ("PublishTime", "Published"),
    ("NumStorage", "Stock"),
    ("NumCanBorrow", "Available"),
    ("NumBookinged", "Reserved"),
]

MANAGE_OPTIONS = [
    ("1", "Add book", "a"),
    ("2", "Update book", "u"),
    ("3", "Delete book", "d"),
    ("4", "Search books", "s"),
    ("5", "View book details and status", "v"),
    ("6", "List all books", "l"),
    ("0", "Back to previous menu", None),
]

SEARCH_OPTIONS = [
    ("1", "Search by title (fuzzy match)", "t"),
    ("2", "Search by author (exact match)", "a"),
    ("3", "Filter by category", "c"),
    ("4", "Search by book ID (exact match)", "i"),
    ("5", "Search by publisher", "p"),
    ("0", "Back to previous menu", None),
]


def book_management_menu():
    while True:
        choice = choose("BOOK MANAGEMENT", MANAGE_OPTIONS)
        if choice in ("0", "b"):
            return
        if choice == "1":
            add_book_flow()
        elif choice == "2":
            update_book_flow()
        elif choice == "3":
            delete_book_flow()
        elif choice == "4":
            search_books_menu()
        elif choice == "5":
            show_book_details_flow()
        elif choice == "6":
            print_title("ALL BOOKS")
            print_table(book_service.get_all_books(), BOOK_COLUMNS)
            pause()


def print_book_status(status):
    book = status["book"]
    print_title(f"BOOK DETAILS - {book['BookId']}")
    fields = [
        ("Title", "BookName"), ("Book ID", "BookId"), ("Author", "Auth"),
        ("Category", "Category"), ("Publisher", "Publisher"),
        ("Publication date", "PublishTime"), ("Stock", "NumStorage"),
        ("Available", "NumCanBorrow"), ("Reservations", "NumBookinged"),
        ("Created", "CreateTime"), ("Last updated", "UpdateTime"),
    ]
    for label, key in fields:
        value = book.get(key)
        print(f"  {label:<18}: {value if value not in (None, '') else '-'}")
    print(f"  {'Past borrows':<18}: {status['history_count']}")
    print("\nCurrent loans:")
    print_table(
        [dict(row, Status="BORROWED") for row in status["active_loans"]],
        [("StudentId", "Student ID"), ("BorrowTime", "Borrowed on"), ("Status", "Status")],
    )
    print("\nReservation queue:")
    print_table(
        status["reservations"],
        [("QueueNo", "Queue No."), ("StudentId", "Student ID")],
    )


def add_book_flow():
    print_title("ADD BOOK")
    print("Enter all book information. Type /b at any prompt to cancel.")
    title = ask("Book title (1-30 characters)", validator.validate_book_title)
    if title is None:
        return
    book_id = ask("Book ID (ISBN recommended)", validator.validate_book_id)
    if book_id is None:
        return
    author = ask("Author (1-20 characters)", validator.validate_author)
    if author is None:
        return
    category = ask("Category (optional, max 10 characters)", validator.validate_category, allow_empty=True)
    if category is None:
        return
    publisher = ask("Publisher (optional, max 30 characters)", validator.validate_publisher, allow_empty=True)
    if publisher is None:
        return
    publish_time = ask("Publication date (optional, YYYY-MM-DD)",
                       validator.validate_publish_time, allow_empty=True)
    if publish_time is None:
        return
    stock = ask("Stock quantity (non-negative integer)", validator.validate_stock)
    if stock is None:
        return

    ok, message = book_service.add_book(
        title, book_id, author,
        category=category or None,
        publisher=publisher or None,
        publish_time=publish_time or None,
        num_storage=stock,
    )
    print(message)
    pause()


def update_book_flow():
    print_title("UPDATE BOOK")
    book_id = ask("Book ID to update", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("Book not found.")
        pause()
        return
    print_table([book], BOOK_COLUMNS)
    print("\nLeave a field blank to keep its current value.")

    prompts = [
        ("Title", "book_name", validator.validate_book_title, "BookName"),
        ("Author", "auth", validator.validate_author, "Auth"),
        ("Category", "category", validator.validate_category, "Category"),
        ("Publisher", "publisher", validator.validate_publisher, "Publisher"),
        ("Publication date", "publish_time", validator.validate_publish_time, "PublishTime"),
        ("Stock quantity", "num_storage", validator.validate_stock, "NumStorage"),
    ]
    updates = {}
    for label, param, check, key in prompts:
        current = book.get(key)
        value = ask(f"{label} [{current if current not in (None, '') else '-'}]",
                    check, allow_empty=True)
        if value is None:
            print("Update cancelled.")
            pause()
            return
        updates[param] = value if value != "" else None

    ok, message = book_service.update_book(book_id, **updates)
    print(message)
    pause()


def delete_book_flow():
    print_title("DELETE BOOK")
    book_id = ask("Book ID to delete", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("Book not found.")
        pause()
        return
    print_table([book], BOOK_COLUMNS)
    if not confirm("Are you sure you want to permanently delete this book?"):
        print("Deletion cancelled.")
        pause()
        return
    ok, message = book_service.delete_book(book_id)
    print(message)
    pause()


def search_books_menu():
    while True:
        choice = choose("BOOK SEARCH", SEARCH_OPTIONS)
        if choice in ("0", "b"):
            return
        results = None
        if choice == "1":
            keyword = ask("Title keyword", non_empty)
            if keyword is None:
                continue
            results = book_service.search_by_title(keyword)
        elif choice == "2":
            author = ask("Author name (exact)", non_empty)
            if author is None:
                continue
            results = book_service.search_by_author(author)
        elif choice == "3":
            category = ask("Category (exact)", non_empty)
            if category is None:
                continue
            results = book_service.search_by_category(category)
        elif choice == "4":
            book_id = ask("Book ID (exact)", validator.validate_book_id)
            if book_id is None:
                continue
            results = book_service.search_by_id(book_id)
        elif choice == "5":
            publisher = ask("Publisher (exact)", non_empty)
            if publisher is None:
                continue
            results = book_service.search_by_publisher(publisher)
        if results is not None:
            print_table(results, BOOK_COLUMNS)
            pause()


def show_book_details_flow():
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    status = book_service.get_book_status(book_id)
    if status is None:
        print("Book not found.")
    else:
        print_book_status(status)
    pause()
