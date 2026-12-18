"""Book menus: search and status for everyone; add, update, delete and list for administrators."""
from cli.console import ask_text, choose, confirm, pause, print_section, print_table, show_result
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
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
LOAN_COLUMNS = [("StudentId", "Student ID"), ("Name", "Name"), ("BorrowTime", "Borrowed")]
QUEUE_COLUMNS = [("QueueNumber", "Queue No."), ("StudentId", "Student ID"), ("Name", "Name"), ("ReservedOn", "Reserved on")]


def _fmt(value):
    return "-" if value is None or value == "" else str(value)


def run_book_menu(is_admin):
    """Book menu. Administrators get maintenance options in addition to search and status."""
    while True:
        options = [
            ("s", "Search books", "search"),
            ("t", "Book status", "status"),
        ]
        if is_admin:
            options += [
                ("a", "Add a book", "add"),
                ("u", "Update book information", "update"),
                ("d", "Delete a book", "delete"),
                ("l", "List all books", "list"),
            ]
        choice = choose("BOOK MANAGEMENT" if is_admin else "BOOK SEARCH", options)
        if choice is None:
            return
        if choice == "search":
            search_books_flow()
        elif choice == "status":
            book_status_flow()
        elif is_admin and not auth_service.require_admin():
            print("Administrator rights are required for this action.")
        elif choice == "add":
            add_book_flow()
        elif choice == "update":
            update_book_flow()
        elif choice == "delete":
            delete_book_flow()
        elif choice == "list":
            print_table(book_service.get_all_books(), BOOK_COLUMNS)
            pause()


def search_books_flow():
    print_section("Search books")
    print("Fill in one or more conditions; leave blank to skip. Title is fuzzy; others are exact.")
    title = ask_text("Title keyword", validate=validator.validate_book_title, required=False, allow_cancel=False)
    author = ask_text("Author (exact)", validate=validator.validate_author, required=False, allow_cancel=False)
    category = ask_text("Category (exact)", validate=validator.validate_category, required=False, allow_cancel=False)
    book_id = ask_text("Book ID (exact)", validate=validator.validate_book_id, required=False, allow_cancel=False)
    publisher = ask_text("Publisher (exact)", validate=validator.validate_publisher, required=False,
                         allow_cancel=False)
    if not any([title, author, category, book_id, publisher]):
        show_result(False, "Please enter at least one search condition.")
        return
    results = book_service.search_books(
        title=title, author=author, category=category, book_id=book_id, publisher=publisher
    )
    print_section(f"{len(results)} book(s) found")
    print_table(results, BOOK_COLUMNS)
    pause()


def book_status_flow():
    print_section("Book status")
    book_id = ask_text("Book ID", validate=validator.validate_book_id)
    if book_id is None:
        return
    status = borrow_service.get_book_status(book_id)
    if status is None:
        show_result(False, "Book not found.")
        return
    book = status["book"]
    print_section("Book details")
    fields = [
        ("Title", "BookName"), ("Book ID", "BookId"), ("Author", "Auth"), ("Category", "Category"),
        ("Publisher", "Publisher"), ("Publish date", "PublishTime"), ("Stock", "NumStorage"),
        ("Available", "NumCanBorrow"), ("Reservations", "NumBookinged"),
    ]
    for label, key in fields:
        print(f"  {label:<14}: {_fmt(book.get(key))}")
    print(f"  {'Status':<14}: {status['status']}")
    print_section("Current loans")
    print_table(status["loans"], LOAN_COLUMNS)
    print_section("Reservation queue")
    print_table(status["queue"], QUEUE_COLUMNS)
    pause()


def _collect(steps):
    """Ask a list of (key, label, validator, required) steps. Returns dict or None if cancelled."""
    values = {}
    for key, label, validate, required in steps:
        value = ask_text(label, validate=validate, required=required)
        if value is None:
            return None
        values[key] = value
    return values


def add_book_flow():
    print_section("Add a book")
    steps = [
        ("book_name", "Book title (1-30 characters)", validator.validate_book_title, True),
        ("book_id", "Book ID (ISBN recommended, 1-30 characters)", validator.validate_book_id, True),
        ("auth", "Author (1-20 characters)", validator.validate_author, True),
        ("category", "Category (optional, max 10 characters)", validator.validate_category, False),
        ("publisher", "Publisher (optional, max 30 characters)", validator.validate_publisher, False),
        ("publish_time", "Publication date YYYY-MM-DD (optional)", validator.validate_optional_date, False),
        ("num_storage", "Stock quantity (non-negative integer)", validator.validate_non_negative_int, True),
    ]
    values = _collect(steps)
    if values is None:
        return
    ok, message = book_service.add_book(
        values["book_name"],
        values["book_id"],
        values["auth"],
        values["category"] or None,
        values["publisher"] or None,
        values["publish_time"] or None,
        validator.parse_non_negative_int(values["num_storage"]),
    )
    show_result(ok, message)


def update_book_flow():
    print_section("Update book information")
    book_id = ask_text("Book ID of the book to update", validate=validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        show_result(False, "Book not found.")
        return
    print_table([book], BOOK_COLUMNS)
    print("Leave a field blank to keep its current value.")
    steps = [
        ("book_name", f"Title [{book['BookName']}]", validator.validate_book_title, False),
        ("auth", f"Author [{book['Auth']}]", validator.validate_author, False),
        ("category", f"Category [{_fmt(book['Category'])}]", validator.validate_category, False),
        ("publisher", f"Publisher [{_fmt(book['Publisher'])}]", validator.validate_publisher, False),
        ("publish_time", f"Publication date [{_fmt(book['PublishTime'])}]",
         validator.validate_optional_date, False),
        ("num_storage", f"Stock quantity [{book['NumStorage']}]", validator.validate_non_negative_int, False),
    ]
    values = _collect(steps)
    if values is None:
        return
    kwargs = {key: (value if value != "" else None) for key, value in values.items()}
    if kwargs["num_storage"] is not None:
        kwargs["num_storage"] = validator.parse_non_negative_int(kwargs["num_storage"])
    ok, message = book_service.update_book(book_id, **kwargs)
    show_result(ok, message)


def delete_book_flow():
    print_section("Delete a book")
    book_id = ask_text("Book ID of the book to delete", validate=validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        show_result(False, "Book not found.")
        return
    print(f"You are about to delete '{book['BookName']}' ({book['BookId']}).")
    print("Its circulation records will also be removed. This cannot be undone.")
    if not confirm("Confirm deletion?"):
        show_result(False, "Deletion cancelled.")
        return
    ok, message = book_service.delete_book(book_id)
    show_result(ok, message)
