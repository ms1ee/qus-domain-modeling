"""Book management (administrators) and book query functions (everyone)."""
from cli.console import ask_valid, confirm, print_header, print_table, read_input, run_menu
from services.book_service import book_service
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"), ("Category", "Category"),
    ("Publisher", "Publisher"), ("PublishTime", "Pub. date"), ("NumStorage", "Stock"),
    ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved"),
]

SEARCH_TYPES = {
    "1": ("title", "Title (fuzzy match)"),
    "2": ("author", "Author (exact)"),
    "3": ("category", "Category (exact)"),
    "4": ("book_id", "Book ID (exact)"),
    "5": ("publisher", "Publisher (exact)"),
}

EDIT_FIELDS = {
    "1": ("book_name", "Title", validator.validate_book_name, True),
    "2": ("auth", "Author", validator.validate_author, True),
    "3": ("category", "Category", validator.validate_category, False),
    "4": ("publisher", "Publisher", validator.validate_publisher, False),
    "5": ("publish_time", "Publication date (YYYY-MM-DD)", validator.validate_date, False),
    "6": ("num_storage", "Stock quantity", validator.validate_stock, True),
}


def search_flow():
    print_header("Book Search")
    filters = {}
    while True:
        print("  Search by: [1] Title  [2] Author  [3] Category  [4] Book ID  [5] Publisher")
        choice = read_input("Choose a condition: ")
        if choice not in SEARCH_TYPES:
            print("  ! Invalid choice.")
            continue
        key, label = SEARCH_TYPES[choice]
        if key in filters:
            print("  ! This condition is already set.")
        else:
            filters[key] = ask_valid(f"  {label}: ")
        if not _more_conditions():
            break
    results = book_service.search_books(**filters)
    print_header(f"Search results ({len(results)} found)")
    print_table(results, BOOK_COLUMNS)


def _more_conditions():
    answer = read_input("Add another condition (all conditions must match)? [y/N]: ").lower()
    return answer in ("y", "yes")


def status_flow():
    print_header("Book Status")
    bid = ask_valid("Book ID: ", validator.validate_book_id)
    status = book_service.get_book_status(bid)
    if status is None:
        print("  ! Book not found.")
        return
    book = status["book"]
    print(f"  Title: {book['BookName']}  |  Author: {book['Auth']}")
    print_table([book], BOOK_COLUMNS)
    print("\n  Current borrowers:")
    print_table(status["borrowers"], [("StudentId", "Student ID"), ("BorrowTime", "Borrowed"),
                                      ("DueDate", "Due"), ("Status", "Status")])
    print("\n  Reservation queue:")
    print_table(status["reservations"], [("QueueNumber", "Queue #"), ("StudentId", "Student ID"),
                                         ("RequestTime", "Requested")])


def add_flow():
    print_header("Add a New Book")
    title = ask_valid("Title (1-30 characters): ", validator.validate_book_name)
    book_id = ask_valid("Book ID (1-30 letters/digits/hyphens, ISBN recommended): ", validator.validate_book_id)
    author = ask_valid("Author (1-20 characters): ", validator.validate_author)
    category = ask_valid("Category (optional, max 10 characters): ", validator.validate_category, required=False)
    publisher = ask_valid("Publisher (optional, max 30 characters): ", validator.validate_publisher, required=False)
    publish_time = ask_valid("Publication date (optional, YYYY-MM-DD): ", validator.validate_date, required=False)
    stock = ask_valid("Stock quantity (non-negative integer): ", validator.validate_stock)
    ok, message = book_service.add_book(title, book_id, author, category or None,
                                        publisher or None, publish_time or None, int(stock))
    print(f"  {message}")


def update_flow():
    print_header("Update Book Information")
    bid = ask_valid("Book ID to update: ", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  ! Book not found.")
        return
    print_table([book], BOOK_COLUMNS)
    print("  Fields: [1] Title [2] Author [3] Category [4] Publisher [5] Publication date [6] Stock quantity")
    choice = read_input("Field to modify: ")
    if choice not in EDIT_FIELDS:
        print("  ! Invalid choice.")
        return
    key, label, check, required = EDIT_FIELDS[choice]
    hint = "" if required else " (Enter to clear)"
    value = ask_valid(f"New {label}{hint}: ", check, required=required)
    ok, message = book_service.update_book(bid, **{key: value})
    print(f"  {message}")


def delete_flow():
    print_header("Delete a Book")
    bid = ask_valid("Book ID to delete: ", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  ! Book not found.")
        return
    print_table([book], BOOK_COLUMNS)
    if not confirm(f"Permanently delete '{book['BookName']}' ({bid})?"):
        print("  Deletion cancelled.")
        return
    ok, message = book_service.delete_book(bid)
    print(f"  {message}")


def list_flow():
    print_header("All Books")
    print_table(book_service.get_all_books(), BOOK_COLUMNS)


def book_menu(is_admin=False):
    """Book menu. Administrators get management options; everyone gets search and status."""
    options = [
        ("1", "Search books", search_flow),
        ("2", "Book status query", status_flow),
    ]
    if is_admin:
        options += [
            ("3", "Add a book", add_flow),
            ("4", "Update book information", update_flow),
            ("5", "Delete a book", delete_flow),
            ("6", "List all books", list_flow),
        ]
    run_menu("Book Management" if is_admin else "Book Query", options)
