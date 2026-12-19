"""Administrator book management menu: add, update, delete, search, status, import and export."""
import os

from cli.actions import book_status_action, print_books, search_menu
from cli.io_utils import Menu, MenuItem, ask, ask_update, confirm
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from utils.validators import validator


def _admin_only(func):
    def wrapper():
        if not auth_service.is_admin():
            print("Permission denied: administrator privileges are required.")
            return
        func()
    return wrapper


@_admin_only
def add_book_flow():
    title = ask("Book title", validator.validate_book_name)
    book_id = ask("Book ID (ISBN recommended)", validator.validate_book_id)
    author = ask("Author", validator.validate_author)
    category = ask("Category (optional)", validator.validate_category, optional=True)
    publisher = ask("Publisher (optional)", validator.validate_publisher, optional=True)
    publish_time = ask("Publication date YYYY-MM-DD (optional)", validator.validate_optional_date, optional=True)
    stock = ask("Stock quantity (optional, default 0)", validator.validate_quantity, optional=True)
    ok, message = book_service.add_book(
        title, book_id, author, category or None, publisher or None,
        publish_time or None, int(stock) if stock else 0,
    )
    print(("[OK] " if ok else "[ERROR] ") + message)


@_admin_only
def update_book_flow():
    book_id = ask("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("Book not found.")
        return
    print(f"Current: title={book.book_name}, author={book.auth}, category={book.category or '-'}, "
          f"publisher={book.publisher or '-'}, published={book.publish_time or '-'}, stock={book.num_storage}")
    title = ask_update("New title", validator.validate_book_name)
    author = ask_update("New author", validator.validate_author)
    category = ask_update("New category", validator.validate_category)
    publisher = ask_update("New publisher", validator.validate_publisher)
    publish_time = ask_update("New publication date YYYY-MM-DD", validator.validate_optional_date)
    stock = ask_update("New stock quantity", validator.validate_quantity)
    ok, message = book_service.update_book(
        book.book_id, book_name=title, auth=author, category=category, publisher=publisher,
        publish_time=publish_time, num_storage=stock,
    )
    print(("[OK] " if ok else "[ERROR] ") + message)


@_admin_only
def delete_book_flow():
    book_id = ask("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("Book not found.")
        return
    if not confirm(f"Permanently delete '{book.book_name}' (ID: {book.book_id})? This cannot be undone."):
        print("Deletion cancelled.")
        return
    ok, message = book_service.delete_book(book.book_id)
    print(("[OK] " if ok else "[ERROR] ") + message)


@_admin_only
def list_books():
    print_books(book_service.get_all_books())


@_admin_only
def import_books_flow():
    path = ask("Path to a JSON or CSV file to import", validator.validate_contact)
    ok, message = book_service.import_books(path)
    print(("[OK] " if ok else "[ERROR] ") + message)


@_admin_only
def export_books_flow():
    default_path = os.path.join(FILE_PATHS["export_dir"], "books.json")
    path = ask(f"Export path (.json or .csv, Enter for {default_path})", optional=True) or default_path
    ok, message = book_service.export_books(path)
    print(("[OK] " if ok else "[ERROR] ") + message)


class BookMenu:
    def run(self):
        if not auth_service.is_admin():
            print("Permission denied: administrator privileges are required.")
            return
        Menu(
            "Book Management",
            [
                MenuItem("1", "Add a book", add_book_flow, "a"),
                MenuItem("2", "Update book information", update_book_flow, "e"),
                MenuItem("3", "Delete a book", delete_book_flow, "d"),
                MenuItem("4", "Search books", search_menu, "f"),
                MenuItem("5", "Book status", book_status_action, "s"),
                MenuItem("6", "List all books", list_books, "l"),
                MenuItem("7", "Import books (JSON/CSV)", import_books_flow, "i"),
                MenuItem("8", "Export books (JSON/CSV)", export_books_flow, "x"),
            ],
        ).run()
