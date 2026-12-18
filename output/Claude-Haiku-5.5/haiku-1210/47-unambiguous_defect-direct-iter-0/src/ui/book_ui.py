"""Book management screens (administrators only)."""
from services.book_service import book_service
from utils.validators import validator
from ui import circulation_ui
from ui.console import (
    ask, ask_required, ask_validated, confirm, pause, print_error, print_header,
    print_info, print_result,
)
from ui.console import admin_only
from ui.menu import Menu, MenuOption


def _ask_keep(label, current, check, allow_clear=False):
    """Prompt showing the current value; Enter keeps it (returns None)."""
    shown = current if current not in (None, "") else "-"
    while True:
        value = ask(f"{label} [{shown}]{' (- to clear)' if allow_clear else ''}: ")
        if value == "":
            return None
        if allow_clear and value == "-":
            return ""
        ok, message = check(value)
        if ok:
            return value
        print_error(message)


@admin_only
def add_book_flow():
    print_header("ADD NEW BOOK")
    bid = ask_required("Book ID (ISBN recommended, 1-30 chars): ", validator.validate_book_id)
    if book_service.get_book_by_id(bid) is not None:
        print_error(f"Book ID '{bid}' already exists. Use 'Modify book' to change it.")
        pause()
        return
    title = ask_required("Title (1-30 characters): ", validator.validate_book_title)
    author = ask_required("Author (1-20 characters): ", validator.validate_author)
    category = ask_validated("Category (optional, max 10 chars): ", validator.validate_category, allow_empty=True)
    publisher = ask_validated("Publisher (optional, max 30 chars): ", validator.validate_publisher, allow_empty=True)
    publish_time = ask_validated("Publication date (YYYY-MM-DD, optional): ",
                                 validator.validate_optional_date, allow_empty=True)
    stock = ask_required("Stock quantity (non-negative integer): ", validator.validate_non_negative_int)
    ok, message = book_service.add_book(title, bid, author, category or None, publisher or None,
                                        publish_time or None, int(stock))
    print_result(ok, message)
    pause()


@admin_only
def modify_book_flow():
    print_header("MODIFY BOOK")
    bid = ask_required("Book ID to modify: ", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print_error("Book not found.")
        pause()
        return
    print_info("Press Enter to keep the current value. Optional fields accept '-' to clear.")
    title = _ask_keep("Title", book["BookName"], validator.validate_book_title)
    author = _ask_keep("Author", book["Auth"], validator.validate_author)
    category = _ask_keep("Category", book["Category"], validator.validate_category, allow_clear=True)
    publisher = _ask_keep("Publisher", book["Publisher"], validator.validate_publisher, allow_clear=True)
    publish_time = _ask_keep("Publication date", book["PublishTime"], validator.validate_optional_date,
                             allow_clear=True)
    stock = _ask_keep("Stock quantity", book["NumStorage"], validator.validate_non_negative_int)
    ok, message = book_service.update_book(bid, title, author, category, publisher, publish_time, stock)
    print_result(ok, message)
    pause()


@admin_only
def delete_book_flow():
    print_header("DELETE BOOK")
    bid = ask_required("Book ID to delete: ", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print_error("Book not found.")
        pause()
        return
    print(f"About to delete: '{book['BookName']}' by {book['Auth']} (ID {book['BookId']}), "
          f"stock {book['NumStorage']}.")
    if not confirm("Deleting a book removes its record permanently."):
        print_info("Deletion cancelled.")
        pause()
        return
    ok, message = book_service.delete_book(bid)
    print_result(ok, message)
    pause()


@admin_only
def search_book_flow():
    circulation_ui.search_flow()


@admin_only
def book_status_flow():
    circulation_ui.status_flow()


def open_book_management():
    @admin_only
    def _open():
        Menu(
            "BOOK MANAGEMENT",
            [
                MenuOption("1", "a", "Add a new book", add_book_flow),
                MenuOption("2", "m", "Modify book information", modify_book_flow),
                MenuOption("3", "d", "Delete a book", delete_book_flow),
                MenuOption("4", "s", "Search books", search_book_flow),
                MenuOption("5", "q", "Book status / details", book_status_flow),
            ],
        ).run()
    _open()
