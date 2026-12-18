"""Administrator book management menu."""
from cli.common import MenuOption, admin_only, ask, ask_int, confirm, print_header, print_table, run_menu, show_result
from cli.user_menu import display_books
from services.book_service import book_service
from utils.validators import validator


@admin_only
def add_book_action():
    print_header("ADD BOOK")
    title = ask("Book title (max 30)", validator.validate_book_title)
    book_id = ask("Book ID (letters, digits, hyphens; max 30)", validator.validate_book_id)
    author = ask("Author (max 20)", validator.validate_author)
    category = ask("Category (optional, max 10)", validator.validate_category, allow_empty=True)
    publisher = ask("Publisher (optional, max 30)", validator.validate_publisher, allow_empty=True)
    publish_time = ask("Publication date (optional, YYYY-MM-DD)", validator.validate_date,
                       allow_empty=True)
    stock = ask_int("Stock quantity (non-negative)", 0)
    ok, msg = book_service.add_book(title, book_id, author, category or None,
                                    publisher or None, publish_time or None, stock)
    show_result(ok, msg)


@admin_only
def update_book_action():
    print_header("UPDATE BOOK")
    book_id = ask("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        show_result(False, "Book not found.")
        return
    print(f"Current: {book['BookName']} | {book['Auth']} | stock {book['NumStorage']} | "
          f"available {book['NumCanBorrow']} | reserved {book['NumBookinged']}")
    print("Leave a field empty to keep it. Enter '-' to clear an optional field.")

    def _optional(label, validate):
        value = ask(label, validate, allow_empty=True)
        if value == "":
            return None
        if value == "-":
            return ""
        return value

    title = ask("New title", validator.validate_book_title, allow_empty=True) or None
    author = ask("New author", validator.validate_author, allow_empty=True) or None
    category = _optional("New category", validator.validate_category)
    publisher = _optional("New publisher", validator.validate_publisher)
    publish_time = _optional("New publication date (YYYY-MM-DD)", validator.validate_date)
    stock_text = ask("New stock quantity", lambda t: validator.validate_non_negative_int(t),
                     allow_empty=True)
    ok, msg = book_service.update_book(
        book_id, book_name=title, auth=author, category=category, publisher=publisher,
        publish_time=publish_time, num_storage=stock_text or None)
    show_result(ok, msg)


@admin_only
def delete_book_action():
    print_header("DELETE BOOK")
    book_id = ask("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        show_result(False, "Book not found.")
        return
    if not confirm(f"Permanently delete '{book['BookName']}' (ID {book_id})?"):
        print("Deletion cancelled.")
        return
    ok, msg = book_service.delete_book(book_id)
    show_result(ok, msg)


@admin_only
def search_action():
    print_header("SEARCH BOOKS")
    title = ask("Title keyword (fuzzy)", validator.validate_book_title, allow_empty=True) or None
    author = ask("Author (exact)", validator.validate_author, allow_empty=True) or None
    category = ask("Category (exact)", validator.validate_category, allow_empty=True) or None
    book_id = ask("Book ID (exact)", validator.validate_book_id, allow_empty=True) or None
    publisher = ask("Publisher (exact)", validator.validate_publisher, allow_empty=True) or None
    rows = book_service.search_books(title=title, author=author, category=category,
                                     book_id=book_id, publisher=publisher)
    print(f"Found {len(rows)} book(s).")
    display_books(rows)


@admin_only
def list_all_action():
    print_header("ALL BOOKS")
    display_books(book_service.get_all_books())


@admin_only
def status_action():
    from cli.user_menu import status_action as show_status
    show_status()


def run_book_menu():
    """Book management sub-menu (administrators only)."""
    options = [
        MenuOption("1", "a", "Add book", add_book_action),
        MenuOption("2", "u", "Update book", update_book_action),
        MenuOption("3", "d", "Delete book", delete_book_action),
        MenuOption("4", "f", "Search books", search_action),
        MenuOption("5", "s", "Book status", status_action),
        MenuOption("6", "l", "List all books", list_all_action),
    ]
    run_menu("BOOK MANAGEMENT", options)
