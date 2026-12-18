"""Administrator book management menu."""
from cli.console import BOOK_COLUMNS, Menu, confirm, pause, print_header, print_table, prompt_update, prompt_valid, show_result
from cli.user_menu import search_books_interactive, show_book_status_interactive
from services.book_service import book_service
from utils.validators import validator


def handle_list_books():
    print_header("All books")
    print_table(book_service.get_all_books(), BOOK_COLUMNS)
    pause()
    return None


def handle_add_book():
    print_header("Add a new book (all fields are saved)")
    title = prompt_valid("Title (1-30 characters)", validator.validate_book_name)
    if title is None:
        return None
    book_id = prompt_valid("Book ID (ISBN recommended)", validator.validate_book_id)
    if book_id is None:
        return None
    if book_service.get_book_by_id(book_id):
        show_result(False, f"Book ID '{book_id}' already exists. Use the update function to modify it.")
        return None
    author = prompt_valid("Author (1-20 characters)", validator.validate_author)
    if author is None:
        return None
    category = prompt_valid("Category", validator.validate_category, optional=True)
    if category is None:
        return None
    publisher = prompt_valid("Publisher", validator.validate_publisher, optional=True)
    if publisher is None:
        return None
    publish_time = prompt_valid("Publication date YYYY-MM-DD", validator.validate_optional_date, optional=True)
    if publish_time is None:
        return None
    stock = prompt_valid("Stock quantity (non-negative integer)", validator.validate_stock)
    if stock is None:
        return None
    ok, message = book_service.add_book(
        title, book_id, author,
        category or None, publisher or None, publish_time or None,
        int(stock),
    )
    show_result(ok, message)
    return None


def handle_update_book():
    book_id = prompt_valid("Book ID to update", validator.validate_book_id)
    if book_id is None:
        return None
    book = book_service.get_book_by_id(book_id)
    if book is None:
        show_result(False, "Book not found.")
        return None
    print("  Current record:")
    print_table([book], BOOK_COLUMNS)
    print("  Press Enter to keep a field unchanged.")
    title = prompt_update("Title", validator.validate_book_name)
    author = prompt_update("Author", validator.validate_author)
    category = prompt_update("Category", validator.validate_category)
    publisher = prompt_update("Publisher", validator.validate_publisher)
    publish_time = prompt_update("Publication date YYYY-MM-DD", validator.validate_optional_date)
    stock = prompt_update("Stock quantity", validator.validate_stock)
    if all(value is None for value in (title, author, category, publisher, publish_time, stock)):
        show_result(False, "No changes were entered.")
        return None
    ok, message = book_service.update_book(
        book_id,
        book_name=title,
        auth=author,
        category=category,
        publisher=publisher,
        publish_time=publish_time,
        num_storage=stock,
    )
    show_result(ok, message)
    return None


def handle_delete_book():
    book_id = prompt_valid("Book ID to delete", validator.validate_book_id)
    if book_id is None:
        return None
    book = book_service.get_book_by_id(book_id)
    if book is None:
        show_result(False, "Book not found.")
        return None
    if not confirm(f"Delete '{book['BookName']}' (ID {book['BookId']})? This cannot be undone."):
        show_result(False, "Deletion cancelled.")
        return None
    ok, message = book_service.delete_book(book_id)
    show_result(ok, message)
    return None


def build_book_admin_menu():
    return Menu(
        "BOOK MANAGEMENT",
        [
            ("1", "l", "List all books", handle_list_books),
            ("2", "s", "Search books (multi-condition)", lambda: search_books_interactive()),
            ("3", "a", "Add a book", handle_add_book),
            ("4", "u", "Update book information", handle_update_book),
            ("5", "d", "Delete a book", handle_delete_book),
            ("6", "t", "Book status and queue", lambda: show_book_status_interactive()),
        ],
        role="admin",
    )
