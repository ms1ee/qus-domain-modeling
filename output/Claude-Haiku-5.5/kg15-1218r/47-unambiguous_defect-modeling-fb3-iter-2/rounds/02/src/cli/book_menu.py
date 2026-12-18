"""Book management menus (administrator) and book search/status (all users)."""
from cli.menu_utils import (clean_path, ensure_logged_in, print_header, print_rows,
                            read_input, read_valid, confirm, run_menu, validate_existing_file)
from services.book_service import book_service
from services.data_io_service import data_io_service
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID", 14), ("BookName", "Title", 24), ("Auth", "Author", 12),
    ("Category", "Category", 10), ("NumStorage", "Stock", 6),
    ("NumCanBorrow", "Avail", 6), ("NumBookinged", "Queue", 6),
]


def _ask_optional_update(prompt, validate_fn):
    """Enter keeps the value (None), '-' clears it (''), otherwise the validated value is returned."""
    while True:
        raw = read_input(prompt)
        if raw == "0":
            return "CANCEL"
        if raw == "":
            return None
        if raw == "-":
            return ""
        ok, msg = validate_fn(raw)
        if ok:
            return raw
        print(f"  Invalid input: {msg} (Enter keeps, '-' clears, 0 cancels)")


def _add_book():
    if not ensure_logged_in(admin=True):
        return
    title = read_valid("Title (1-30 characters): ", validator.validate_book_name)
    if title is None:
        return
    bid = read_valid("Book ID (1-30, letters/digits/hyphens): ", validator.validate_book_id)
    if bid is None:
        return
    if book_service.get_book_by_id(bid) is not None:
        print(f"  Book ID '{bid}' already exists. Use 'Update book information' instead.")
        return
    author = read_valid("Author (1-20 characters): ", validator.validate_author)
    if author is None:
        return
    category = read_valid("Category (optional, up to 10): ",
                          lambda v: validator.validate_optional_text(v, 10, "Category"), optional=True)
    if category is None:
        return
    publisher = read_valid("Publisher (optional, up to 30): ",
                           lambda v: validator.validate_optional_text(v, 30, "Publisher"), optional=True)
    if publisher is None:
        return
    pub_time = read_valid("Publication date (YYYY-MM-DD, optional): ",
                          validator.validate_optional_date, optional=True)
    if pub_time is None:
        return
    stock = read_valid("Stock quantity (non-negative integer): ", validator.validate_stock)
    if stock is None:
        return
    ok, msg = book_service.add_book(title, bid, author, category or None,
                                    publisher or None, pub_time or None, stock)
    print(f"  {msg}")


def _update_book():
    if not ensure_logged_in(admin=True):
        return
    bid = read_valid("Book ID to update (0 to cancel): ", validator.validate_book_id)
    if bid is None:
        return
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  No book found with that ID.")
        return
    print(f"  Current: '{book.book_name}' by {book.auth}, category={book.category or '-'}, "
          f"publisher={book.publisher or '-'}, date={book.publish_time or '-'}, stock={book.num_storage}")
    print("  Press Enter to keep a value, '-' to clear an optional field, 0 to cancel.")
    fields = {}
    steps = [
        ("book_name", "New title: ", validator.validate_book_name),
        ("auth", "New author: ", validator.validate_author),
        ("category", "New category: ", lambda v: validator.validate_optional_text(v, 10, "Category")),
        ("publisher", "New publisher: ", lambda v: validator.validate_optional_text(v, 30, "Publisher")),
        ("publish_time", "New publication date (YYYY-MM-DD): ", validator.validate_optional_date),
        ("num_storage", "New total stock: ", validator.validate_stock),
    ]
    for key, prompt, fn in steps:
        value = _ask_optional_update(prompt, fn)
        if value == "CANCEL":
            return
        if value is not None:
            fields[key] = value
    if not fields:
        print("  No changes were made.")
        return
    ok, msg = book_service.update_book(bid, **fields)
    print(f"  {msg}")


def _delete_book():
    if not ensure_logged_in(admin=True):
        return
    bid = read_valid("Book ID to delete (0 to cancel): ", validator.validate_book_id)
    if bid is None:
        return
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  No book found with that ID.")
        return
    if not confirm(f"Delete '{book.book_name}' ({bid})? This cannot be undone."):
        print("  Deletion cancelled.")
        return
    ok, msg = book_service.delete_book(bid)
    print(f"  {msg}")


def _list_all():
    if not ensure_logged_in():
        return
    print_rows([b.to_dict() for b in book_service.get_all_books()], BOOK_COLUMNS)


def _optional_search_text(prompt, max_len):
    while True:
        value = read_input(prompt)
        if len(value) > max_len:
            print(f"  Input must not exceed {max_len} characters.")
            continue
        ok, msg = validator.validate_optional_text(value, max_len, "Search text")
        if ok:
            return value
        print(f"  Invalid input: {msg}")


def search_books_interactive():
    """Multi-condition search; empty fields are skipped."""
    if not ensure_logged_in():
        return
    print_header("BOOK SEARCH")
    print("  Leave a field empty to skip it. Title is a fuzzy match; other fields are exact.")
    title = _optional_search_text("Title keyword: ", 30)
    author = _optional_search_text("Author (exact): ", 20)
    category = _optional_search_text("Category (exact): ", 10)
    publisher = _optional_search_text("Publisher (exact): ", 30)
    book_id = _optional_search_text("Book ID (exact): ", 30)
    if not any([title, author, category, publisher, book_id]):
        print("  At least one search condition is required.")
        return
    results = book_service.search_books(title=title, author=author, category=category,
                                        publisher=publisher, book_id=book_id)
    print_rows([b.to_dict() for b in results], BOOK_COLUMNS)


def show_book_status(show_details=False):
    """Detailed book status. Borrower identities are shown to administrators only."""
    if not ensure_logged_in():
        return
    bid = read_valid("Book ID (0 to cancel): ", validator.validate_book_id)
    if bid is None:
        return
    status = book_service.get_book_status(bid)
    if status is None:
        print("  No book found with that ID.")
        return
    b = status["book"]
    print_header("BOOK STATUS")
    print(f"  Title: {b.book_name}\n  Book ID: {b.book_id}\n  Author: {b.auth}")
    print(f"  Category: {b.category or '-'}\n  Publisher: {b.publisher or '-'}")
    print(f"  Publication date: {b.publish_time or '-'}")
    print(f"  Total copies: {b.num_storage}\n  Available: {b.num_can_borrow}")
    print(f"  On loan: {b.on_loan}\n  Reservations in queue: {b.num_booked}")
    if b.num_can_borrow > 0:
        state = "Available for borrowing"
    elif b.num_booked < b.num_storage:
        state = "Out of stock - reservations accepted"
    else:
        state = "Out of stock - reservation queue full"
    print(f"  Circulation status: {state}")
    if show_details:
        print("  Current borrowers:")
        print_rows(status["borrowers"], [("StudentId", "Student ID", 12), ("BorrowTime", "Borrowed on", 12)])
        print("  Reservation queue:")
        print_rows(status["queue"], [("BookingState", "Position", 9), ("StudentId", "Student ID", 12)])


def _import_books():
    if not ensure_logged_in(admin=True):
        return
    path = read_valid("Path to book file (.json or .csv, 0 to cancel): ", validate_existing_file)
    if path is None:
        return
    ok, msg = data_io_service.import_books(clean_path(path))
    print(f"  {msg}")


def _export_books():
    if not ensure_logged_in(admin=True):
        return
    path = data_io_service.export_books_json()
    print(f"  Books exported to: {path}" if path else "  Export failed. See logs/system.log.")


def run_book_management():
    if not ensure_logged_in(admin=True):
        return
    options = [
        ("1", "Add book", _add_book),
        ("2", "Update book information", _update_book),
        ("3", "Delete book (with confirmation)", _delete_book),
        ("4", "Search books (multi-condition)", search_books_interactive),
        ("5", "List all books", _list_all),
        ("6", "Book status query", lambda: show_book_status(True)),
        ("7", "Import books (JSON/CSV)", _import_books),
        ("8", "Export books to JSON", _export_books),
    ]
    run_menu("BOOK MANAGEMENT", options, back_label="Back to admin menu", help_topic="input")
