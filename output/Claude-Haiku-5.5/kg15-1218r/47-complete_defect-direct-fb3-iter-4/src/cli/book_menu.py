"""Administrator book management: CRUD, search, status, batch import/export."""
from cli.console import (
    MenuItem, ask, ask_valid, ask_yes_no, pause, print_table, print_title,
    report, run_menu, show_error, show_info, show_success,
)
from cli.user_menu import search_books_interactive, show_book_status
from services.auth_service import auth_service
from services.book_service import book_service
from utils.validators import validator


def _path_input(prompt):
    return ask(prompt).strip().strip('"').strip("'")


def add_book_action():
    print_title("Add Book")
    show_info("Type /back at any prompt to cancel.")
    book_id = ask_valid("Book ID (letters, digits, hyphen; ISBN recommended): ", validator.validate_book_id)
    title = ask_valid("Title: ", validator.validate_book_name)
    author = ask_valid("Author: ", validator.validate_author)
    category = ask_valid("Category (optional): ", validator.validate_category, optional=True)
    publisher = ask_valid("Publisher (optional): ", validator.validate_publisher, optional=True)
    publish_time = ask_valid("Publication date YYYY-MM-DD (optional): ", validator.validate_publish_time, optional=True)
    stock = ask_valid("Stock quantity: ", validator.validate_stock)
    ok, message = book_service.add_book(
        title, book_id, author,
        category=category or None,
        publisher=publisher or None,
        publish_time=publish_time or None,
        num_storage=int(stock),
    )
    report(ok, message)
    return None


def update_book_action():
    book_id = ask_valid("Book ID to update: ", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        show_error("Book not found.")
        return None
    print(f"Current: '{book['BookName']}' by {book['Auth']} | stock {book['NumStorage']} "
          f"| available {book['NumCanBorrow']} | reserved {book['NumBookinged']}")
    show_info("Press Enter to keep the current value.")
    title = ask_valid(f"New title [{book['BookName']}]: ", validator.validate_book_name, optional=True)
    author = ask_valid(f"New author [{book['Auth']}]: ", validator.validate_author, optional=True)
    category = ask_valid("New category (optional): ", validator.validate_category, optional=True)
    publisher = ask_valid("New publisher (optional): ", validator.validate_publisher, optional=True)
    publish_time = ask_valid("New publication date YYYY-MM-DD (optional): ", validator.validate_publish_time, optional=True)
    stock = ask_valid("New stock quantity (optional): ", validator.validate_stock, optional=True)
    ok, message = book_service.update_book(
        book_id,
        book_name=title or None,
        auth=author or None,
        category=category or None,
        publisher=publisher or None,
        publish_time=publish_time or None,
        num_storage=stock or None,
    )
    report(ok, message)
    return None


def delete_book_action():
    book_id = ask_valid("Book ID to delete: ", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        show_error("Book not found.")
        return None
    show_info(f"About to delete '{book['BookName']}' (ID: {book_id}).")
    if not ask_yes_no("Are you sure you want to delete this book? This cannot be undone"):
        show_info("Deletion cancelled.")
        return None
    ok, message = book_service.delete_book(book_id)
    report(ok, message)
    return None


def import_books_action():
    path = _path_input("Path to a .json or .csv file with book records: ")
    if not path:
        show_error("No file path was provided.")
        return None
    ok, message = book_service.import_books(path)
    report(ok, message)
    return None


def export_books_action():
    path = book_service.export_books_json()
    if path:
        show_success(f"Book data exported to {path}")
    else:
        show_error("Export failed. Check the directory permissions and logs/system.log.")
    return None


def low_stock_action():
    rows = book_service.get_low_stock_books()
    print_title("Books with insufficient stock")
    print_table(rows, [("BookId", "Book ID"), ("BookName", "Title"), ("NumStorage", "Stock quantity")])
    pause()
    return None


def run_book_management():
    if not auth_service.is_admin():
        show_error("Administrator privileges required.")
        return None
    items = [
        MenuItem("Add book", "a", add_book_action),
        MenuItem("Update book", "u", update_book_action),
        MenuItem("Delete book", "d", delete_book_action),
        MenuItem("Search books", "s", search_books_interactive),
        MenuItem("Book details and circulation status", "i", lambda: show_book_status(show_borrowers=True)),
        MenuItem("Low-stock books", "l", low_stock_action),
        MenuItem("Import books (JSON/CSV)", "m", import_books_action),
        MenuItem("Export book data (JSON)", "e", export_books_action),
    ]
    run_menu("Book Management", items, exit_label="Back to administrator menu")
    return None
