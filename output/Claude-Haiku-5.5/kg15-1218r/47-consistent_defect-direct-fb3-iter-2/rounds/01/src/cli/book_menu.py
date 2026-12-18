"""Administrator book management: add, update, delete, search and list."""

from cli.circulation_menu import search_flow, status_flow
from cli.common import (
    BOOK_COLUMNS,
    ask,
    choose,
    confirm,
    print_header,
    print_result,
    print_table,
    require_admin,
    safe_action,
)
from services.book_service import book_service
from utils.validators import (
    validate_author,
    validate_book_id,
    validate_book_title,
    validate_category,
    validate_optional_date,
    validate_publisher,
    validate_stock,
)


@safe_action
def add_book_flow():
    print_header("ADD BOOK")
    name = ask("Book title (1-30 characters)", validate_book_title)
    bid = ask("Book ID (ISBN recommended)", validate_book_id)
    author = ask("Author (1-20 characters)", validate_author)
    category = ask("Category (optional)", validate_category, optional=True)
    publisher = ask("Publisher (optional)", validate_publisher, optional=True)
    publish_time = ask("Publication date YYYY-MM-DD (optional)", validate_optional_date, optional=True)
    stock = ask("Stock quantity", validate_stock, optional=True)
    ok, msg = book_service.add_book(name, bid, author, category, publisher, publish_time, stock or 0)
    print_result(ok, msg)


@safe_action
def update_book_flow():
    print_header("UPDATE BOOK")
    bid = ask("Book ID to update", validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print_result(False, "No book with that ID was found.")
        return
    print(f"  Current: '{book['BookName']}' by {book['Auth']} | stock {book['NumStorage']} "
          f"| available {book['NumCanBorrow']}")
    print("  Press Enter to keep the current value.")
    title = ask("New title", validate_book_title, optional=True)
    author = ask("New author", validate_author, optional=True)
    category = ask("New category", validate_category, optional=True)
    publisher = ask("New publisher", validate_publisher, optional=True)
    publish_time = ask("New publication date (YYYY-MM-DD)", validate_optional_date, optional=True)
    stock = ask("New stock quantity", validate_stock, optional=True)
    mapping = {
        "book_name": title,
        "auth": author,
        "category": category,
        "publisher": publisher,
        "publish_time": publish_time,
        "num_storage": stock,
    }
    changes = {key: value for key, value in mapping.items() if value is not None}
    if not changes:
        print_result(False, "No changes were entered.")
        return
    ok, msg = book_service.update_book(bid, **changes)
    print_result(ok, msg)


@safe_action
def delete_book_flow():
    print_header("DELETE BOOK")
    bid = ask("Book ID to delete", validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print_result(False, "No book with that ID was found.")
        return
    if not confirm(f"Delete '{book['BookName']}' ({bid})? This cannot be undone"):
        print_result(False, "Deletion cancelled.")
        return
    ok, msg = book_service.delete_book(bid)
    print_result(ok, msg)


@safe_action
def list_books_flow():
    print_header("ALL BOOKS")
    books = book_service.get_all_books()
    print(f"  {len(books)} book(s) in the catalogue.")
    print_table(books, BOOK_COLUMNS)


def book_management_menu():
    if not require_admin():
        return
    options = [
        ("a", "Add book"),
        ("u", "Update book"),
        ("d", "Delete book"),
        ("s", "Search books"),
        ("l", "List all books"),
        ("t", "Book status"),
    ]
    actions = [add_book_flow, update_book_flow, delete_book_flow, search_flow, list_books_flow, status_flow]
    while True:
        idx = choose("BOOK MANAGEMENT", options)
        if idx is None:
            return
        actions[idx]()
