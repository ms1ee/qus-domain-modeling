"""Book management, search and book status screens."""
from cli.console import (
    ask_update_value,
    ask_valid,
    confirm,
    print_header,
    print_message,
    print_table,
    prompt,
    require_admin,
    require_login,
    run_menu,
)
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from utils.validators import validator

BOOK_COLUMNS = ["BookId", "BookName", "Auth", "Category", "Publisher",
                "PublishTime", "NumStorage", "NumCanBorrow", "NumBookinged"]


def print_book_details(book):
    stock = int(book.get("NumStorage") or 0)
    available = int(book.get("NumCanBorrow") or 0)
    print(f"  Title        : {book.get('BookName')}")
    print(f"  Book ID      : {book.get('BookId')}")
    print(f"  Author       : {book.get('Auth')}")
    print(f"  Category     : {book.get('Category') or '-'}")
    print(f"  Publisher    : {book.get('Publisher') or '-'}")
    print(f"  Publish date : {book.get('PublishTime') or '-'}")
    print(f"  Stock        : {stock}")
    print(f"  Available    : {available}")
    print(f"  On loan      : {stock - available}")
    print(f"  Reserved     : {book.get('NumBookinged') or 0}")


def _search_handler(label, func):
    def handler():
        value = prompt(label)
        if not value:
            print_message(False, "The search keyword cannot be empty.")
            return
        print_table(func(value), BOOK_COLUMNS)
    return handler


def _multi_search():
    print_header("Multi-condition search (leave blank to skip a field)")
    title = prompt("Title contains")
    author = prompt("Author (exact)")
    category = prompt("Category (exact)")
    publisher = prompt("Publisher (exact)")
    book_id = prompt("Book ID (exact)")
    if not any([title, author, category, publisher, book_id]):
        print_message(False, "Enter at least one search condition.")
        return
    print_table(book_service.search_books(title=title, author=author, category=category,
                                          publisher=publisher, book_id=book_id), BOOK_COLUMNS)


def run_search_menu():
    options = [
        ("t", "Fuzzy search by title", _search_handler("Title keyword", book_service.search_by_title)),
        ("a", "Exact search by author", _search_handler("Author name", book_service.search_by_author)),
        ("c", "Filter by category", _search_handler("Category", book_service.search_by_category)),
        ("i", "Exact search by book ID", _search_handler("Book ID", book_service.search_by_id)),
        ("p", "Search by publisher", _search_handler("Publisher", book_service.search_by_publisher)),
        ("m", "Multi-condition search", _multi_search),
    ]
    run_menu("Book Search", options)


def run_book_status():
    if not require_login():
        return
    bid = ask_valid("Book ID", validator.validate_book_id)
    info = borrow_service.get_book_circulation(bid)
    if info is None:
        print_message(False, "Book not found.")
        return
    book = info["book"]
    print_header(f"Book status: {book['BookName']}")
    print_book_details(book)
    print(f"  Reservation queue length : {len(info['queue'])}")
    print(f"  Total circulation records: {info['total_borrows']}")
    if auth_service.is_admin():
        print("\n  Current borrowers:")
        print_table(info["borrowers"], ["StudentId", "BorrowTime", "DueDate", "Overdue"])
        print("\n  Reservation queue:")
        print_table(info["queue"], ["StudentId", "BookingState"])


def add_book_flow():
    if not require_admin():
        return
    print_header("Add a new book")
    name = ask_valid("Book title (1-30 characters)", validator.validate_book_title)
    bid = ask_valid("Book ID (letters, digits, hyphens; ISBN recommended)", validator.validate_book_id)
    if book_service.get_book_by_id(bid) is not None:
        print_message(False, "This book ID already exists. Use 'Update' to modify the record.")
        return
    author = ask_valid("Author (1-20 characters)", validator.validate_author)
    category = ask_valid("Category (optional, up to 10 characters)", validator.validate_category, allow_empty=True)
    publisher = ask_valid("Publisher (optional, up to 30 characters)", validator.validate_publisher, allow_empty=True)
    publish_date = ask_valid("Publication date YYYY-MM-DD (optional)", validator.validate_date, allow_empty=True)
    stock = ask_valid("Stock quantity (non-negative integer)", validator.validate_quantity)
    ok, msg = book_service.add_book(name, bid, author, category or None, publisher or None,
                                    publish_date or None, stock)
    print_message(ok, msg)


def update_book_flow():
    if not require_admin():
        return
    bid = prompt("Book ID to update")
    book = book_service.get_book_by_id(bid)
    if book is None:
        print_message(False, "Book not found.")
        return
    print_book_details(book)
    print("  Press Enter at any prompt to keep the current value.")
    name = ask_update_value("New title", validator.validate_book_title)
    author = ask_update_value("New author", validator.validate_author)
    category = ask_update_value("New category", validator.validate_category)
    publisher = ask_update_value("New publisher", validator.validate_publisher)
    publish_date = ask_update_value("New publication date (YYYY-MM-DD)", validator.validate_date)
    stock = ask_update_value("New stock quantity", validator.validate_quantity)
    ok, msg = book_service.update_book(bid, book_name=name, auth=author, category=category,
                                       publisher=publisher, publish_time=publish_date, num_storage=stock)
    print_message(ok, msg)


def delete_book_flow():
    if not require_admin():
        return
    bid = prompt("Book ID to delete")
    book = book_service.get_book_by_id(bid)
    if book is None:
        print_message(False, "Book not found.")
        return
    print_book_details(book)
    if not confirm(f"Permanently delete '{book['BookName']}' ({bid})?"):
        print_message(True, "Deletion cancelled.")
        return
    ok, msg = book_service.delete_book(bid)
    print_message(ok, msg)


def list_books():
    if not require_login():
        return
    print_table(book_service.get_all_books(), BOOK_COLUMNS)


def run_book_management_menu():
    if not require_admin():
        return
    options = [
        ("a", "Add a book", add_book_flow),
        ("e", "Update book information", update_book_flow),
        ("x", "Delete a book", delete_book_flow),
        ("s", "Search books", run_search_menu),
        ("l", "List all books", list_books),
        ("k", "Book status query", run_book_status),
    ]
    run_menu("Book Management", options)
