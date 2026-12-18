"""Book management (administrators) and book search/status (everyone)."""
from cli.common import (
    confirm,
    print_error,
    print_header,
    print_info,
    print_success,
    print_table,
    read_valid,
    run_menu,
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
    ("PublishTime", "Published"),
    ("NumStorage", "Stock"),
    ("NumCanBorrow", "Available"),
    ("NumBookinged", "Reserved"),
]


def _report(ok, message):
    if ok:
        print_success(message)
    else:
        print_error(message)


def show_books(books):
    print_table([book.to_dict() for book in books], BOOK_COLUMNS)
    print_info(f"{len(books)} book(s) found.")


def show_book_status(book_id):
    """Print the details and circulation status of one book."""
    status = borrow_service.get_book_status(book_id)
    if status is None:
        print_error("Book not found.")
        return
    book = status["book"]
    print_header(f"Book Status: {book.book_name}")
    print_info(f"Book ID        : {book.book_id}")
    print_info(f"Title          : {book.book_name}")
    print_info(f"Author         : {book.author}")
    print_info(f"Category       : {book.category or '-'}")
    print_info(f"Publisher      : {book.publisher or '-'}")
    print_info(f"Publish date   : {book.publish_time or '-'}")
    print_info(f"Stock          : {book.num_storage}")
    print_info(f"Available      : {book.num_can_borrow}")
    print_info(f"Reserved       : {book.num_booked}")
    print("\nCurrent borrowers:")
    print_table(status["loans"], [("StudentId", "Student ID"), ("BorrowTime", "Borrowed on")])
    print("\nReservation queue:")
    print_table(status["reservations"], [("BookingState", "Queue No."), ("StudentId", "Student ID"),
                                         ("RequestTime", "Requested on")])


# ----- search ----------------------------------------------------------------
def _keyword(message):
    def validate(value):
        text = (value or "").strip()
        if not text:
            return False, "Keyword cannot be empty."
        if len(text) > 30:
            return False, "Keyword must not exceed 30 characters."
        return True, ""

    return read_valid(message, validate)


def search_title_flow():
    show_books(book_service.search_by_title(_keyword("Title keyword (partial match): ")))


def search_author_flow():
    show_books(book_service.search_by_author(_keyword("Author name (exact match): ")))


def search_category_flow():
    show_books(book_service.search_by_category(_keyword("Category (exact match): ")))


def search_id_flow():
    book = book_service.get_book_by_id(read_valid("Book ID (exact match): ", validator.validate_book_id))
    show_books([book] if book else [])


def search_publisher_flow():
    show_books(book_service.search_by_publisher(_keyword("Publisher (exact match): ")))


def search_all_flow():
    show_books(book_service.get_all_books())


def search_flow():
    """Multi-condition book search menu."""
    items = [
        ("t", "Fuzzy search by title", search_title_flow),
        ("a", "Exact search by author", search_author_flow),
        ("c", "Filter by category", search_category_flow),
        ("i", "Exact search by book ID", search_id_flow),
        ("p", "Search by publisher", search_publisher_flow),
        ("l", "List all books", search_all_flow),
    ]
    run_menu("Book Search", items, back_label="Back to previous menu")


# ----- management (administrators) -----------------------------------------
def add_book_flow():
    print_header("Add Book")
    title = read_valid("Title (1-30 characters): ", validator.validate_book_name)
    book_id = read_valid("Book ID (ISBN recommended, max 30): ", validator.validate_book_id)
    author = read_valid("Author (1-20 characters): ", validator.validate_author)
    category = read_valid("Category (optional, max 10): ", validator.validate_category)
    publisher = read_valid("Publisher (optional, max 30): ", validator.validate_publisher)
    publish_time = read_valid("Publication date (YYYY-MM-DD, optional): ", validator.validate_optional_date)
    stock = read_valid("Stock quantity (non-negative integer): ", validator.validate_quantity)
    ok, message = book_service.add_book(
        title,
        book_id,
        author,
        category or None,
        publisher or None,
        publish_time or None,
        int(stock),
    )
    _report(ok, message)


def update_book_flow():
    print_header("Update Book")
    book_id = read_valid("Book ID to update: ", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error("Book not found.")
        return
    print_info("Press Enter to keep the current value.")
    current = {
        "book_name": book.book_name,
        "auth": book.author,
        "category": book.category or "",
        "publisher": book.publisher or "",
        "publish_time": book.publish_time or "",
        "num_storage": str(book.num_storage),
    }
    fields = [
        ("book_name", "Title", validator.validate_book_name),
        ("auth", "Author", validator.validate_author),
        ("category", "Category", validator.validate_category),
        ("publisher", "Publisher", validator.validate_publisher),
        ("publish_time", "Publication date (YYYY-MM-DD)", validator.validate_optional_date),
        ("num_storage", "Stock quantity", validator.validate_quantity),
    ]
    changes = {}
    for key, label, validate in fields:
        value = read_valid(f"{label} [{current[key]}]: ", validate, default=current[key])
        if value != current[key]:
            changes[key] = value
    if "num_storage" in changes:
        changes["num_storage"] = int(changes["num_storage"])
    if not changes:
        print_info("No changes were made.")
        return
    ok, message = book_service.update_book(book_id, **changes)
    _report(ok, message)


def delete_book_flow():
    print_header("Delete Book")
    book_id = read_valid("Book ID to delete: ", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error("Book not found.")
        return
    if not confirm(f"Delete book '{book.book_name}' (ID {book.book_id})? This cannot be undone."):
        print_info("Deletion cancelled.")
        return
    ok, message = book_service.delete_book(book.book_id)
    _report(ok, message)


def book_status_flow():
    print_header("Book Status")
    show_book_status(read_valid("Book ID: ", validator.validate_book_id))


def run_book_management():
    """Administrator book management menu."""
    items = [
        ("a", "Add a book", add_book_flow),
        ("u", "Update book information", update_book_flow),
        ("d", "Delete a book", delete_book_flow),
        ("s", "Search books", search_flow),
        ("v", "View book status", book_status_flow),
    ]
    run_menu("Book Management", items, back_result=None, back_label="Back to administrator menu")
