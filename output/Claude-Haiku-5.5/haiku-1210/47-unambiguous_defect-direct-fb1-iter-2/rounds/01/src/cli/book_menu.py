"""Book management (administrator) and book search/status views (all users)."""
from cli.console import (
    Menu,
    MenuItem,
    ask,
    confirm,
    error,
    info,
    print_table,
    report,
    require_admin,
    section,
)
from services.book_service import book_service
from services.borrow_service import borrow_service
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID"),
    ("BookName", "Title"),
    ("Auth", "Author"),
    ("Category", "Category"),
    ("Publisher", "Publisher"),
    ("PublishTime", "Pub. date"),
    ("NumStorage", "Stock"),
    ("NumCanBorrow", "Available"),
    ("NumBookinged", "Reserved"),
]
LOAN_COLUMNS = [("StudentId", "Student ID"), ("BorrowTime", "Borrowed"), ("DueDate", "Due date"), ("Overdue", "Overdue")]
QUEUE_COLUMNS = [("QueuePosition", "Queue #"), ("StudentId", "Student ID")]


def _run_search(label, search_fn):
    keyword = ask(label, validator.validate_search_keyword)
    results = search_fn(keyword)
    section(f"Results for '{keyword}': {len(results)} book(s)")
    print_table(results, BOOK_COLUMNS)


def _search_title():
    _run_search("Title keyword (partial match)", book_service.search_by_title)


def _search_author():
    _run_search("Author name (exact)", book_service.search_by_author)


def _search_category():
    _run_search("Category (exact)", book_service.search_by_category)


def _search_book_id():
    _run_search("Book ID (exact)", book_service.search_by_book_id)


def _search_publisher():
    _run_search("Publisher name (exact)", book_service.search_by_publisher)


def _list_all_books():
    books = book_service.get_all_books()
    section(f"All books ({len(books)})")
    print_table(books, BOOK_COLUMNS)


def book_search_menu():
    """Multi-condition book search menu available to every logged-in user."""
    Menu(
        "BOOK SEARCH",
        [
            MenuItem("1", "t", "Search by title (fuzzy)", _search_title),
            MenuItem("2", "a", "Search by author (exact)", _search_author),
            MenuItem("3", "c", "Filter by category", _search_category),
            MenuItem("4", "i", "Find by book ID (exact)", _search_book_id),
            MenuItem("5", "p", "Search by publisher", _search_publisher),
            MenuItem("6", "l", "List all books", _list_all_books),
        ],
    ).run()


def show_book_status(book_id=None):
    """Show detailed book information together with its circulation status."""
    if book_id is None:
        book_id = ask("Book ID", validator.validate_book_id)
    detail = borrow_service.get_book_circulation(book_id)
    if detail is None:
        error("Book not found.")
        return
    book = detail["book"]
    inventory = book_service.get_inventory_summary(book)
    section(f"Book status: {book['BookName']}")
    fields = [
        ("Book ID", book["BookId"]),
        ("Title", book["BookName"]),
        ("Author", book["Auth"]),
        ("Category", book["Category"] or "-"),
        ("Publisher", book["Publisher"] or "-"),
        ("Publication date", book["PublishTime"] or "-"),
        ("Total stock", inventory["total"]),
        ("Available now", inventory["available"]),
        ("On loan", inventory["on_loan"]),
        ("Reserved (queue)", inventory["reserved"]),
    ]
    for label, value in fields:
        print(f"  {label:<18}: {value}")
    section("Current loans")
    print_table(detail["loans"], LOAN_COLUMNS)
    section("Reservation queue")
    print_table(detail["queue"], QUEUE_COLUMNS)


def _add_book():
    section("Add a new book (type /back to cancel)")
    book_name = ask("Title (1-30 characters)", validator.validate_book_name)
    book_id = ask("Book ID (ISBN recommended)", validator.validate_book_id)
    if book_service.get_book_by_id(book_id) is not None:
        error(f"Book ID '{book_id}' already exists. Use 'Update book' to modify it.")
        return
    author = ask("Author (1-20 characters)", validator.validate_author)
    category = ask("Category (1-10 characters)", validator.validate_category, optional=True)
    publisher = ask("Publisher (1-30 characters)", validator.validate_publisher, optional=True)
    publish_time = ask("Publication date (YYYY-MM-DD)", validator.validate_optional_date, optional=True)
    stock = ask("Stock quantity (non-negative integer)", validator.validate_non_negative_int)
    report(*book_service.add_book(book_name, book_id, author, category, publisher, publish_time, stock))


def _update_book():
    book_id = ask("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        error("Book not found.")
        return

    def make_action(field, label, check, optional=False):
        def action():
            value = ask(f"New {label}", check, optional=optional)
            report(*book_service.update_book(book_id, **{field: value or ""}))
        return action

    menu = Menu(
        f"UPDATE BOOK {book_id} - {book['BookName']}",
        [
            MenuItem("1", "t", "Title", make_action("book_name", "title", validator.validate_book_name)),
            MenuItem("2", "a", "Author", make_action("auth", "author", validator.validate_author)),
            MenuItem("3", "c", "Category", make_action("category", "category", validator.validate_category, True)),
            MenuItem("4", "p", "Publisher", make_action("publisher", "publisher", validator.validate_publisher, True)),
            MenuItem("5", "d", "Publication date", make_action("publish_time", "publication date (YYYY-MM-DD)",
                                                               validator.validate_optional_date, True)),
            MenuItem("6", "s", "Stock quantity", make_action("num_storage", "stock quantity",
                                                             validator.validate_non_negative_int)),
        ],
        back_label="Done",
    )
    menu.run()


def _delete_book():
    book_id = ask("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        error("Book not found.")
        return
    info(f"About to delete '{book['BookName']}' (ID {book_id}).")
    if not confirm("This permanently removes the book record and its past circulation history."):
        info("Deletion cancelled.")
        return
    report(*book_service.delete_book(book_id))


def run_book_management():
    if not require_admin():
        return
    Menu(
        "BOOK MANAGEMENT",
        [
            MenuItem("1", "a", "Add a book", _add_book),
            MenuItem("2", "u", "Update book information", _update_book),
            MenuItem("3", "d", "Delete a book", _delete_book),
            MenuItem("4", "s", "Search books", book_search_menu),
            MenuItem("5", "l", "List all books", _list_all_books),
            MenuItem("6", "t", "Book status and circulation", show_book_status),
        ],
    ).run()
