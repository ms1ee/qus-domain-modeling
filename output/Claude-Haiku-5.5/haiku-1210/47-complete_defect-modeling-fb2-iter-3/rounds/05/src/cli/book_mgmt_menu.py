"""Administrator book management: add, update, delete, query and batch operations."""
from cli.book_query import print_books, search_books_interactive, show_book_status_interactive
from cli.console import (MenuItem, ask_valid, confirm, ensure_admin, print_header, read_line,
                         run_menu, show_result)
from cli.data_menu import export_books_action, import_books_action
from services.book_service import book_service
from utils.validators import validator


def _list_books():
    if not ensure_admin():
        return None
    print_books(book_service.get_all_books())
    return None


def _add_book():
    if not ensure_admin():
        return None
    print_header("Add a Book")
    title = ask_valid("Title (1-30 chars, Enter to cancel): ",
                      lambda v: validator.validate_text(v, 30, True), allow_cancel=True)
    if title is None:
        return None
    book_id = ask_valid("Book ID / ISBN (1-30 chars): ", validator.validate_book_id)
    author = ask_valid("Author (1-20 chars): ", lambda v: validator.validate_text(v, 20, True))
    category = ask_valid("Category (optional, max 10): ",
                         lambda v: validator.validate_text(v, 10, False), optional=True)
    publisher = ask_valid("Publisher (optional, max 30): ",
                          lambda v: validator.validate_text(v, 30, False), optional=True)
    publish_time = ask_valid("Publication date (YYYY-MM-DD, optional): ",
                             lambda v: validator.validate_date(v), optional=True)
    stock = ask_valid("Stock quantity (non-negative integer): ", validator.validate_non_negative_int)
    show_result(book_service.add_book(title, book_id, author, category or None, publisher or None,
                                      publish_time or None, int(stock)))
    return None


def _update_book():
    if not ensure_admin():
        return None
    book_id = ask_valid("Book ID to update (Enter to cancel): ", validator.validate_book_id, allow_cancel=True)
    if book_id is None:
        return None
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  [!] Book not found.")
        return None
    print(f"  Current: {book.bookName} | {book.author} | stock {book.numStorage} | available {book.numCanBorrow}")
    print("  Press Enter to keep the current value.")
    changes = {}
    title = ask_valid(f"Title [{book.bookName}]: ", lambda v: validator.validate_text(v, 30, True), optional=True)
    author = ask_valid(f"Author [{book.author}]: ", lambda v: validator.validate_text(v, 20, True), optional=True)
    category = ask_valid(f"Category [{book.category or '-'}]: ",
                         lambda v: validator.validate_text(v, 10, False), optional=True)
    publisher = ask_valid(f"Publisher [{book.publisher or '-'}]: ",
                          lambda v: validator.validate_text(v, 30, False), optional=True)
    publish_time = ask_valid(f"Publication date [{book.publishTime or '-'}]: ",
                             lambda v: validator.validate_date(v), optional=True)
    stock = ask_valid(f"Stock quantity [{book.numStorage}]: ", validator.validate_non_negative_int, optional=True)
    if title:
        changes["book_name"] = title
    if author:
        changes["auth"] = author
    if category:
        changes["category"] = category
    if publisher:
        changes["publisher"] = publisher
    if publish_time:
        changes["publish_time"] = publish_time
    if stock:
        changes["num_storage"] = stock
    if not changes:
        print("  No changes were entered.")
        return None
    show_result(book_service.update_book(book_id, **changes))
    return None


def _delete_book():
    if not ensure_admin():
        return None
    book_id = ask_valid("Book ID to delete (Enter to cancel): ", validator.validate_book_id, allow_cancel=True)
    if book_id is None:
        return None
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  [!] Book not found.")
        return None
    if not confirm(f"Delete book '{book.bookName}' ({book.bookId})?"):
        print("  Deletion cancelled.")
        return None
    show_result(book_service.delete_book(book_id))
    return None


def run_book_mgmt_menu() -> None:
    if not ensure_admin():
        return
    items = [
        MenuItem(("1", "l"), "List all books", _list_books),
        MenuItem(("2", "s"), "Search books (multi-condition)", search_books_interactive),
        MenuItem(("3", "a"), "Add a book", _add_book),
        MenuItem(("4", "u"), "Update book information", _update_book),
        MenuItem(("5", "d"), "Delete a book (confirmation required)", _delete_book),
        MenuItem(("6", "i"), "Book status query", show_book_status_interactive),
        MenuItem(("7", "m"), "Batch import books (JSON/CSV)", import_books_action),
        MenuItem(("8", "x"), "Batch export books (JSON)", export_books_action),
    ]
    run_menu("Administrator Menu > Book Management", items)
