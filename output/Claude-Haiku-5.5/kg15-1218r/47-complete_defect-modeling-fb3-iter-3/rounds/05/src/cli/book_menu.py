"""Book search, book status and administrator book management."""
from cli.common import (ask_validated, confirm, ensure_admin, print_header, print_table,
                        read_input, run_menu)
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from config.settings import LIBRARY_SETTINGS
from utils.validators import validator

LOAN_DAYS = LIBRARY_SETTINGS["loan_period_days"]


def _book_title_ok(value):
    return validator.validate_text(value, "Book title", 30, required=True)


def _author_ok(value):
    return validator.validate_text(value, "Author", 20, required=True)


def _category_ok(value):
    return validator.validate_text(value, "Category", 10, required=False)


def _publisher_ok(value):
    return validator.validate_text(value, "Publisher", 30, required=False)


def _stock_ok(value):
    return validator.validate_non_negative_int(value, "Stock quantity")


def show_books(books):
    print_table(
        ["Book ID", "Title", "Author", "Category", "Publisher", "Published",
         "Stock", "Available", "Reserved"],
        [[b.book_id, b.book_name, b.author, b.category, b.publisher, b.publish_time,
          b.num_storage, b.num_can_borrow, b.num_booking] for b in books],
    )


def _show_one_book(book):
    print(f"  Book ID    : {book.book_id}")
    print(f"  Title      : {book.book_name}")
    print(f"  Author     : {book.author}")
    print(f"  Category   : {book.category or '-'}")
    print(f"  Publisher  : {book.publisher or '-'}")
    print(f"  Published  : {book.publish_time or '-'}")
    print(f"  Stock      : {book.num_storage}  (available {book.num_can_borrow}, "
          f"reserved {book.num_booking})")


def list_all_flow():
    print_header("All Books")
    show_books(book_service.get_all_books())


def search_by_title_flow():
    keyword = ask_validated("Title keyword", validator.validate_search_keyword)
    show_books(book_service.search_by_title(keyword))


def search_by_author_flow():
    author = ask_validated("Author (exact name)", _author_ok)
    show_books(book_service.search_by_author(author))


def search_by_category_flow():
    category = ask_validated("Category", _category_ok)
    show_books(book_service.search_by_category(category))


def search_by_id_flow():
    book_id = ask_validated("Book ID (exact)", validator.validate_book_id)
    show_books(book_service.search_by_book_id(book_id))


def search_by_publisher_flow():
    publisher = ask_validated("Publisher (exact name)", _publisher_ok)
    show_books(book_service.search_by_publisher(publisher))


def multi_search_flow():
    print_header("Multi-condition Search (Enter to skip a condition)")
    title = ask_validated("Title keyword", validator.validate_search_keyword, optional=True)
    author = ask_validated("Author", _author_ok, optional=True)
    category = ask_validated("Category", _category_ok, optional=True)
    book_id = ask_validated("Book ID", validator.validate_book_id, optional=True)
    publisher = ask_validated("Publisher", _publisher_ok, optional=True)
    show_books(book_service.search_books(title=title, author=author, category=category,
                                         book_id=book_id, publisher=publisher))


def search_books_menu():
    run_menu("Book Search", [
        ("1", "t", "Fuzzy search by title", search_by_title_flow),
        ("2", "a", "Exact search by author", search_by_author_flow),
        ("3", "c", "Filter by category", search_by_category_flow),
        ("4", "i", "Exact search by book ID", search_by_id_flow),
        ("5", "p", "Search by publisher", search_by_publisher_flow),
        ("6", "m", "Multi-condition search", multi_search_flow),
        ("7", "l", "List all books", list_all_flow),
    ])


def book_status_flow():
    print_header("Book Status")
    book_id = ask_validated("Book ID", validator.validate_book_id)
    status = borrow_service.get_book_status(book_id)
    if status is None:
        print("  [!] Book not found.")
        return
    _show_one_book(status["book"])
    print("  Active loans:")
    print_table(["Student ID", "Name", "Borrowed", "Due date", "Status"],
                [[l.student_id, l.user_name, l.borrow_time, l.due_date(LOAN_DAYS),
                  "OVERDUE" if l.is_overdue(LOAN_DAYS) else "On time"]
                 for l in status["loans"]])
    print("  Reservation queue:")
    print_table(["Queue #", "Student ID", "Name", "Reserved on"],
                [[r.booking_state, r.student_id, r.user_name, r.borrow_time]
                 for r in status["reservations"]])


def _add_book_flow():
    print_header("Add a Book (Enter /b to cancel)")
    title = ask_validated("Book title", _book_title_ok)
    book_id = ask_validated("Book ID (ISBN recommended)", validator.validate_book_id)
    author = ask_validated("Author", _author_ok)
    category = ask_validated("Category", _category_ok, optional=True)
    publisher = ask_validated("Publisher", _publisher_ok, optional=True)
    publish_time = ask_validated("Publication date (YYYY-MM-DD)",
                                 validator.validate_optional_date, optional=True)
    stock = ask_validated("Stock quantity", _stock_ok)
    ok, msg = book_service.add_book(title, book_id, author, category, publisher,
                                    publish_time, int(stock))
    print(msg)


def _ask_update(label, current, check, allow_clear=True):
    shown = "" if current in (None, "") else current
    while True:
        hint = "Enter '-' to clear" if allow_clear else "Enter to keep"
        value = read_input(f"{label} [{shown}] ({hint}): ")
        if value == "":
            return None
        if value == "-" and allow_clear:
            return ""
        ok, msg = check(value)
        if ok:
            return value
        print(f"  [!] {msg}")


def _update_book_flow():
    print_header("Update Book Information")
    book_id = ask_validated("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  [!] Book not found.")
        return
    _show_one_book(book)
    print("  Press Enter to keep the current value.")
    title = _ask_update("Book title", book.book_name, _book_title_ok, allow_clear=False)
    author = _ask_update("Author", book.author, _author_ok, allow_clear=False)
    category = _ask_update("Category", book.category, _category_ok)
    publisher = _ask_update("Publisher", book.publisher, _publisher_ok)
    publish_time = _ask_update("Publication date", book.publish_time,
                               validator.validate_optional_date)
    stock = _ask_update("Stock quantity", book.num_storage, _stock_ok, allow_clear=False)
    values = (title, author, category, publisher, publish_time, stock)
    if all(v is None for v in values):
        print("  No changes were made.")
        return
    if not confirm("Save these changes?"):
        print("  Update cancelled.")
        return
    ok, msg = book_service.update_book(
        book_id, book_name=title, auth=author, category=category, publisher=publisher,
        publish_time=publish_time,
        num_storage=int(stock) if stock not in (None, "") else None)
    print(msg)


def _delete_book_flow():
    print_header("Delete a Book")
    book_id = ask_validated("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  [!] Book not found.")
        return
    _show_one_book(book)
    if not confirm(f"Permanently delete '{book.book_name}' ({book.book_id})?"):
        print("  Deletion cancelled.")
        return
    ok, msg = book_service.delete_book(book_id)
    print(msg)


def _export_books_flow():
    path = data_io_service.export_books_json()
    print(f"Books exported to {path}" if path else "Export failed. See the system log.")


def _import_books_flow():
    path = read_input("Path to a .json or .csv file: ")
    ok, msg = data_io_service.import_books(path)
    print(msg)


def run_book_management():
    """Administrator book management (add, update, delete, query, import/export)."""
    if not ensure_admin():
        return
    run_menu("Book Management", [
        ("1", "a", "Add a book", _add_book_flow),
        ("2", "u", "Update book information", _update_book_flow),
        ("3", "d", "Delete a book", _delete_book_flow),
        ("4", "s", "Search / view books", search_books_menu),
        ("5", "t", "View book status and circulation", book_status_flow),
        ("6", "e", "Export books (JSON)", _export_books_flow),
        ("7", "i", "Import books (JSON/CSV)", _import_books_flow),
    ])
