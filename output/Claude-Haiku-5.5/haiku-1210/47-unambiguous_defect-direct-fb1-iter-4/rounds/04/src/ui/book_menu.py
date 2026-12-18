"""Book management (administrators) and book search/status views (all users)."""

from services.book_service import book_service
from ui.console import (Menu, MenuItem, ask, ask_validated, confirm, pause,
                        print_heading, print_table)
from ui.forms import collect_book_details, collect_search_criteria
from utils.validators import validator

BOOK_COLUMNS = ["BookId", "BookName", "Auth", "Category", "Publisher", "PublishTime",
                "NumStorage", "NumCanBorrow", "NumBookinged"]
BOOK_HEADERS = ["Book ID", "Title", "Author", "Category", "Publisher", "Published",
                "Stock", "Available", "Reserved"]


def _show_book_details(book):
    for label, key in (("Book ID", "BookId"), ("Title", "BookName"), ("Author", "Auth"),
                       ("Category", "Category"), ("Publisher", "Publisher"),
                       ("Published", "PublishTime"), ("Stock", "NumStorage"),
                       ("Available", "NumCanBorrow"), ("Reserved", "NumBookinged")):
        value = book.get(key)
        print(f"  {label:<10}: {'-' if value in (None, '') else value}")


def _ask_existing_book():
    while True:
        book_id = ask_validated("Book ID", validator.validate_book_id)
        book = book_service.get_book_by_id(book_id)
        if book:
            return book
        print(f"  No book found with ID '{book_id}'. Try again or type !cancel.")


def _add_book():
    details = collect_book_details()
    _success, message = book_service.add_book(**details)
    print(f"  {message}")
    pause()


def _optional(prompt, validate):
    value = ask_validated(prompt, validate, allow_empty=True)
    return value if value else None


def _update_book():
    book = _ask_existing_book()
    print_heading("CURRENT DETAILS")
    _show_book_details(book)
    print("  Leave a field blank to keep its current value.")
    book_name = _optional("New title", validator.validate_book_name)
    author = _optional("New author", validator.validate_author)
    category = _optional("New category", validator.validate_category)
    publisher = _optional("New publisher", validator.validate_publisher)
    publish_time = _optional("New publication date YYYY-MM-DD", validator.validate_optional_date)
    stock_text = ask_validated("New stock quantity", lambda v: validator.validate_non_negative_int(v, "Stock quantity"),
                               allow_empty=True)
    num_storage = stock_text if stock_text else None
    _success, message = book_service.update_book(
        book["BookId"], book_name=book_name, auth=author, category=category,
        publisher=publisher, publish_time=publish_time, num_storage=num_storage)
    print(f"  {message}")
    pause()


def _delete_book():
    book = _ask_existing_book()
    _show_book_details(book)
    if not confirm(f"Permanently delete book '{book['BookName']}' ({book['BookId']})?"):
        print("  Deletion cancelled.")
        pause()
        return
    _success, message = book_service.delete_book(book["BookId"])
    print(f"  {message}")
    pause()


def _list_books():
    print_table(book_service.get_all_books(), BOOK_COLUMNS, BOOK_HEADERS)
    pause()


def search_books_flow():
    """Multi-condition book search shared by users and administrators."""
    criteria = collect_search_criteria()
    results = book_service.search_books(**criteria)
    print_heading("SEARCH RESULTS")
    print_table(results, BOOK_COLUMNS, BOOK_HEADERS)
    pause()


def book_status_flow():
    """Show a book's details with its active loans and reservation queue."""
    book_id = ask_validated("Book ID", validator.validate_book_id)
    status = book_service.get_book_status(book_id)
    if status is None:
        print(f"  No book found with ID '{book_id}'.")
        pause()
        return
    print_heading("BOOK STATUS")
    _show_book_details(status)
    print_heading("ACTIVE LOANS")
    print_table(status["active_loans"], ["StudentId", "Name", "BorrowTime"],
                ["Student ID", "Name", "Borrowed"])
    print_heading("RESERVATION QUEUE")
    print_table(status["reservations"], ["QueuePosition", "StudentId", "Name"],
                ["Queue No.", "Student ID", "Name"])
    pause()


def run_book_management():
    menu = Menu("BOOK MANAGEMENT", [
        MenuItem("Add book", _add_book, "a"),
        MenuItem("Update book", _update_book, "u"),
        MenuItem("Delete book", _delete_book, "d"),
        MenuItem("Search books", search_books_flow, "s"),
        MenuItem("List all books", _list_books, "l"),
        MenuItem("Book status query", book_status_flow, "t"),
    ])
    return menu.run()
