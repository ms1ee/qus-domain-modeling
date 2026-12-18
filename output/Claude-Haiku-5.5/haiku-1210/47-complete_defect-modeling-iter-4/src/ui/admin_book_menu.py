"""Administrator book management menu."""
from services.book_service import book_service
from ui.console import (
    ask_valid, confirm, ensure_admin, print_books, print_error, print_message, print_header,
)
from ui.forms import collect_book
from ui.menu import Menu
from ui.user_menu import book_status_flow, search_books_flow
from utils.validators import validator


def add_book_flow():
    data = collect_book()
    if data is None:
        return
    ok, message = book_service.add_book(**data)
    print_message(ok, message)


def update_book_flow():
    book_id = ask_valid("Book ID to update", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error("Book not found.")
        return
    print_books([book])
    print("Leave a field empty to keep its current value.")
    fields = [
        ("book_name", "Title", validator.validate_book_title, book.book_name),
        ("auth", "Author", validator.validate_author, book.author),
        ("category", "Category", validator.validate_category, book.category),
        ("publisher", "Publisher", validator.validate_publisher, book.publisher),
        ("publish_time", "Publication date YYYY-MM-DD", validator.validate_date, book.publish_time),
        ("num_storage", "Stock quantity", validator.validate_stock, book.num_storage),
    ]
    changes = {}
    for key, label, validate_fn, current in fields:
        value = ask_valid(f"{label} [{current if current is not None else '-'}]",
                          validate_fn, allow_empty=True)
        if value is None:
            print("Update cancelled.")
            return
        if value != "" and value != str(current if current is not None else ""):
            changes[key] = value
    if not changes:
        print("No changes were made.")
        return
    ok, message = book_service.update_book(book_id, **changes)
    print_message(ok, message)
    if ok:
        print_header("UPDATED BOOK RECORD")
        updated = book_service.get_book_by_id(book_id)
        if updated is not None:
            print_books([updated])


def delete_book_flow():
    book_id = ask_valid("Book ID to delete", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error("Book not found.")
        return
    print_books([book])
    if not confirm(f"Permanently delete '{book.book_name}' and its circulation records?"):
        print("Deletion cancelled.")
        return
    ok, message = book_service.delete_book(book_id)
    print_message(ok, message)


def list_all_books():
    books = book_service.get_all_books()
    print(f"Total books: {len(books)}")
    print_books(books)


def run_book_management():
    if not ensure_admin():
        return
    Menu("BOOK MANAGEMENT", [
        ("1", "a", "Add book", add_book_flow),
        ("2", "u", "Update book", update_book_flow),
        ("3", "d", "Delete book", delete_book_flow),
        ("4", "s", "Search books", search_books_flow),
        ("5", "t", "Book status and circulation", book_status_flow),
        ("6", "l", "List all books", list_all_books),
    ], back_label="Back", back_shortcut="x").run()
