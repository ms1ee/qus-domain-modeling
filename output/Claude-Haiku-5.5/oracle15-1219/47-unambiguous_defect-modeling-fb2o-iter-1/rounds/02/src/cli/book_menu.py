"""Book management (administrator) plus search and status flows shared with regular users."""
from cli.console import (
    Menu, CANCEL_TOKEN, ask, ask_valid, banner, confirm, pause, print_table, show_result,
)
from services.book_service import book_service
from utils.validators import validator

BOOK_HEADERS = ["Book ID", "Title", "Author", "Category", "Publisher",
                "Publish Date", "Stock", "Available", "Queue"]


def book_rows(books):
    return [
        [b.book_id, b.book_name, b.author, b.category or "-", b.publisher or "-",
         b.publish_time or "-", b.num_storage, b.num_can_borrow, b.num_booking]
        for b in books
    ]


def _optional(checker):
    def wrapper(value):
        if not value.strip():
            return True, ""
        return checker(value)
    return wrapper


def _required(checker):
    def wrapper(value):
        if not value.strip():
            return False, "Value cannot be empty."
        return checker(value)
    return wrapper


def _ask_update(label, current, checker, clearable):
    """Returns (status, value); status is 'keep', 'set' or 'cancel'."""
    shown = "-" if current in (None, "") else str(current)
    hint = "Enter keeps current" + (", '-' clears" if clearable else "")
    while True:
        raw = ask(f"{label} [{shown}] ({hint}, {CANCEL_TOKEN} to abort): ")
        if raw.lower() == CANCEL_TOKEN:
            return "cancel", None
        if raw == "":
            return "keep", None
        if clearable and raw == "-":
            return "set", ""
        ok, error = checker(raw)
        if ok:
            return "set", raw
        print(f"  Invalid input: {error}")


def add_book_flow():
    banner("ADD BOOK")
    print("Enter all book information. Type /cancel at any prompt to abort.")
    title = ask_valid("Title (1-30 characters): ", validator.validate_book_title)
    if title is None:
        return
    book_id = ask_valid("Book ID (1-30 letters/digits/hyphens, ISBN recommended): ",
                        validator.validate_book_id)
    if book_id is None:
        return
    if book_service.get_book_by_id(book_id):
        show_result(False, f"Book ID '{book_id}' already exists. Use 'Modify book' to change it.")
        pause()
        return
    author = ask_valid("Author (1-20 characters): ", validator.validate_author)
    if author is None:
        return
    category = ask_valid("Category (optional, 1-10 characters, Enter to skip): ",
                         validator.validate_category)
    if category is None:
        return
    publisher = ask_valid("Publisher (optional, 1-30 characters, Enter to skip): ",
                          validator.validate_publisher)
    if publisher is None:
        return
    publish_time = ask_valid("Publication date (optional, YYYY-MM-DD, Enter to skip): ",
                             _optional(validator.validate_date))
    if publish_time is None:
        return
    stock = ask_valid("Stock quantity (non-negative integer): ",
                      validator.validate_non_negative_int)
    if stock is None:
        return
    ok, message = book_service.add_book(title, book_id, author, category or None,
                                        publisher or None, publish_time or None, int(stock))
    show_result(ok, message)
    pause()


def modify_book_flow():
    banner("MODIFY BOOK")
    book_id = ask_valid("Book ID to modify: ", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        show_result(False, f"No book with ID '{book_id}'.")
        pause()
        return
    print_table(BOOK_HEADERS, book_rows([book]))
    prompts = [
        ("book_name", "Title", validator.validate_book_title, False, book.book_name),
        ("auth", "Author", validator.validate_author, False, book.author),
        ("category", "Category", validator.validate_category, True, book.category),
        ("publisher", "Publisher", validator.validate_publisher, True, book.publisher),
        ("publish_time", "Publication date", _optional(validator.validate_date), True,
         book.publish_time),
        ("num_storage", "Stock quantity", validator.validate_non_negative_int, False,
         book.num_storage),
    ]
    fields = {}
    for key, label, checker, clearable, current in prompts:
        status, value = _ask_update(label, current, checker, clearable)
        if status == "cancel":
            print("Operation cancelled.")
            return
        if status == "set":
            fields[key] = value
    if not fields:
        print("No changes were entered.")
        pause()
        return
    if "num_storage" in fields:
        fields["num_storage"] = int(fields["num_storage"])
    ok, message = book_service.update_book(book_id, **fields)
    show_result(ok, message)
    pause()


def delete_book_flow():
    banner("DELETE BOOK")
    book_id = ask_valid("Book ID to delete: ", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        show_result(False, f"No book with ID '{book_id}'.")
        pause()
        return
    print_table(BOOK_HEADERS, book_rows([book]))
    if not confirm(f"Are you sure you want to delete '{book.book_name}' ({book_id})? "
                   "Its circulation history will also be removed"):
        print("Deletion cancelled.")
        pause()
        return
    ok, message = book_service.delete_book(book_id)
    show_result(ok, message)
    pause()


def _search(kind):
    prompts = {
        "title": ("Title keyword (fuzzy match)", validator.validate_book_title),
        "author": ("Author name (exact match)", validator.validate_author),
        "category": ("Category (exact match)", validator.validate_category),
        "book_id": ("Book ID (exact match)", validator.validate_book_id),
        "publisher": ("Publisher (exact match)", validator.validate_publisher),
    }
    label, checker = prompts[kind]
    value = ask_valid(f"{label}: ", _required(checker))
    if value is None:
        return
    books = book_service.search_books(**{kind: value})
    print_table(BOOK_HEADERS, book_rows(books))
    pause()


def search_books_flow():
    menu = Menu(
        "BOOK SEARCH",
        [
            ("t", "Fuzzy search by title", lambda: _search("title")),
            ("a", "Exact search by author", lambda: _search("author")),
            ("c", "Filter by category", lambda: _search("category")),
            ("i", "Exact search by book ID", lambda: _search("book_id")),
            ("p", "Search by publisher", lambda: _search("publisher")),
        ],
        help_topic="functions",
    )
    menu.run()


def list_all_books_flow():
    print_table(BOOK_HEADERS, book_rows(book_service.get_all_books()))
    pause()


def book_status_flow():
    banner("BOOK STATUS")
    book_id = ask_valid("Book ID: ", validator.validate_book_id)
    if book_id is None:
        return
    status = book_service.get_book_status(book_id)
    if status is None:
        show_result(False, f"No book with ID '{book_id}'.")
        pause()
        return
    book = status["book"]
    print(f"Title      : {book.book_name}")
    print(f"Book ID    : {book.book_id}")
    print(f"Author     : {book.author}")
    print(f"Category   : {book.category or '-'}")
    print(f"Publisher  : {book.publisher or '-'}")
    print(f"Publish    : {book.publish_time or '-'}")
    print(f"Stock      : {book.num_storage}")
    print(f"Available  : {book.num_can_borrow}")
    print(f"Queue size : {book.num_booking}")
    print("\nCurrent loans:")
    print_table(["Student ID", "Borrow Date"],
                [[r["StudentId"], r["BorrowTime"]] for r in status["loans"]])
    print("\nReservation queue:")
    print_table(["Position", "Student ID"],
                [[r["BookingState"], r["StudentId"]] for r in status["reservations"]])
    pause()


def book_management_menu():
    menu = Menu(
        "BOOK MANAGEMENT",
        [
            ("a", "Add a book", add_book_flow),
            ("m", "Modify book information", modify_book_flow),
            ("d", "Delete a book", delete_book_flow),
            ("s", "Search books", search_books_flow),
            ("l", "List all books", list_all_books_flow),
            ("i", "View book status", book_status_flow),
        ],
        help_topic="admin",
    )
    return menu.run()
