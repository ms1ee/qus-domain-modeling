"""Administrator book management: add, modify, delete and list books."""
from services.auth_service import auth_service
from services.book_service import book_service
from ui.console import Menu, ask, ask_update, confirm, pause, print_table, show_result
from ui.query_ui import list_all_books_flow, book_status_flow, print_book_detail, search_books_flow
from utils.validators import validator


def add_book_flow():
    print("\n----- Add book (all fields) -----")
    title = ask("Book title (1-30 characters)", validator.validate_book_name)
    if title is None:
        return None
    book_id = ask("Book ID (ISBN recommended, max 30)", validator.validate_book_id)
    if book_id is None:
        return None
    author = ask("Author (1-20 characters)", validator.validate_author)
    if author is None:
        return None
    category = ask("Category (optional, max 10; Enter to skip)", validator.validate_category)
    if category is None:
        return None
    publisher = ask("Publisher (optional, max 30; Enter to skip)", validator.validate_publisher)
    if publisher is None:
        return None
    publish_time = ask("Publication date (YYYY-MM-DD, Enter to skip)", validator.validate_optional_date)
    if publish_time is None:
        return None
    stock = ask("Stock quantity (non-negative integer)", validator.validate_non_negative_int)
    if stock is None:
        return None
    ok, message = book_service.add_book(
        title, book_id, author, category or None, publisher or None, publish_time or None, int(stock)
    )
    show_result(ok, message)
    if ok:
        saved = book_service.get_book_by_id(book_id)
        if saved:
            print_book_detail(saved)
    pause()
    return None


def update_book_flow():
    print("\n----- Modify book -----")
    book_id = ask("Book ID to modify", validator.validate_book_id)
    if book_id is None:
        return None
    book = book_service.get_book_by_id(book_id)
    if book is None:
        show_result(False, "Book not found.")
        pause()
        return None
    print_book_detail(book)
    fields = {}
    steps = [
        ("Book title", "book_name", book.book_name, validator.validate_book_name),
        ("Author", "auth", book.author, validator.validate_author),
        ("Category", "category", book.category, validator.validate_category),
        ("Publisher", "publisher", book.publisher, validator.validate_publisher),
        ("Publication date", "publish_time", book.publish_time, validator.validate_optional_date),
        ("Stock quantity", "num_storage", book.num_storage, validator.validate_non_negative_int),
    ]
    for label, key, current, check in steps:
        cancelled, value = ask_update(label, current, check)
        if cancelled:
            print("  Modification cancelled.")
            pause()
            return None
        if value is not None:
            fields[key] = value
    if not fields:
        print("  No changes entered.")
        pause()
        return None
    ok, message = book_service.update_book(book_id, **fields)
    show_result(ok, message)
    if ok:
        refreshed = book_service.get_book_by_id(book_id)
        if refreshed:
            print("  Current record after modification:")
            print_book_detail(refreshed)
    pause()
    return None


def delete_book_flow():
    print("\n----- Delete book -----")
    book_id = ask("Book ID to delete", validator.validate_book_id)
    if book_id is None:
        return None
    book = book_service.get_book_by_id(book_id)
    if book is None:
        show_result(False, "Book not found.")
        pause()
        return None
    print_book_detail(book)
    if not confirm(f"Permanently delete '{book.book_name}' ({book.book_id}) and its circulation records?"):
        print("  Deletion cancelled.")
        pause()
        return None
    ok, message = book_service.delete_book(book_id)
    show_result(ok, message)
    pause()
    return None


def build_book_menu():
    _ = auth_service  # administrator context is enforced by the admin menu
    menu = Menu("Book Management")
    menu.add("1", "a", "Add book", add_book_flow)
    menu.add("2", "e", "Modify book", update_book_flow)
    menu.add("3", "x", "Delete book", delete_book_flow)
    menu.add("4", "s", "Search books", search_books_flow)
    menu.add("5", "l", "List all books", list_all_books_flow)
    menu.add("6", "t", "Book status", book_status_flow)
    menu.add_back()
    return menu
