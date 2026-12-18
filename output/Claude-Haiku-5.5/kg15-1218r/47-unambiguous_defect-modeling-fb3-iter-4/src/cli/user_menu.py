"""Regular user menu: borrow, return, reserve and query functions."""
from cli.console import (
    ask_optional,
    confirm,
    pause,
    print_table,
    prompt_valid,
    read_line,
)
from cli.menu import MenuOption, run_menu
from services.auth_service import auth_service
from services.book_service import book_service
from utils.validators import validator


def _student_id():
    return auth_service.current_user.student_id


def _require_login():
    if not auth_service.is_logged_in():
        print("  Please log in first.")
        return False
    return True


def print_books(books):
    headers = ["Book ID", "Title", "Author", "Category", "Publisher", "Published", "Stock", "Available", "Reserved"]
    rows = [
        [
            b.book_id, b.book_name, b.auth, b.category or "-", b.publisher or "-",
            b.publish_time or "-", b.num_storage, b.num_can_borrow, b.num_booked,
        ]
        for b in books
    ]
    print_table(headers, rows)


def search_books_action():
    print("  Multi-condition search. Leave a field empty to skip it (all filled fields must match).")
    title = read_line("  Title keyword (fuzzy match): ")
    author = read_line("  Author (exact match): ")
    category = read_line("  Category (exact match): ")
    book_id = read_line("  Book ID (exact match): ")
    publisher = read_line("  Publisher (exact match): ")
    for label, value, limit in (("Title", title, 30), ("Author", author, 20), ("Category", category, 10),
                                ("Book ID", book_id, 30), ("Publisher", publisher, 30)):
        if len(value) > limit:
            print(f"  Invalid input: {label} search text must be at most {limit} characters.")
            return
    books = book_service.search_books(title or None, author or None, category or None,
                                      book_id or None, publisher or None)
    if books is None:
        print("  Search failed due to a database error. Please try again later.")
        return
    print(f"  Found {len(books)} book(s):")
    print_books(books)


def book_status_action():
    bid = prompt_valid("  Book ID", validator.validate_book_id)
    if bid is None:
        return
    status = _book_status(bid)
    if status is None:
        print("  Book not found.")
        return
    book = status["book"]
    print(f"  Title: {book.book_name}\n  Author: {book.auth}\n  Category: {book.category or '-'}")
    print(f"  Publisher: {book.publisher or '-'}\n  Published: {book.publish_time or '-'}")
    print(f"  Stock: {book.num_storage} | Available: {book.num_can_borrow} | Reserved: {book.num_booked}")
    print("  Current loans:")
    print_table(["Student ID", "Name", "Borrowed on"],
                [[r["StudentId"], r["Name"], r["BorrowTime"]] for r in status["loans"]])
    print("  Reservation queue:")
    print_table(["Position", "Student ID", "Name"],
                [[r["BookingState"], r["StudentId"], r["Name"]] for r in status["queue"]])


def _book_status(bid):
    from services.borrow_service import borrow_service
    return borrow_service.get_book_status(bid)


def borrow_action():
    if not _require_login():
        return
    bid = prompt_valid("  Book ID to borrow", validator.validate_book_id)
    if bid is None:
        return
    from services.borrow_service import borrow_service
    _, message = borrow_service.borrow_book(_student_id(), bid)
    print(f"  {message}")


def return_action():
    if not _require_login():
        return
    bid = prompt_valid("  Book ID to return", validator.validate_book_id)
    if bid is None:
        return
    from services.borrow_service import borrow_service
    _, message = borrow_service.return_book(_student_id(), bid)
    print(f"  {message}")


def reserve_action():
    if not _require_login():
        return
    bid = prompt_valid("  Book ID to reserve", validator.validate_book_id)
    if bid is None:
        return
    from services.borrow_service import borrow_service
    _, message = borrow_service.reserve_book(_student_id(), bid)
    print(f"  {message}")


def cancel_reservation_action():
    if not _require_login():
        return
    bid = prompt_valid("  Book ID of reservation to cancel", validator.validate_book_id)
    if bid is None:
        return
    if not confirm(f"  Cancel your reservation for book '{bid}'?"):
        print("  Cancelled. Reservation kept.")
        return
    from services.borrow_service import borrow_service
    _, message = borrow_service.cancel_reservation(_student_id(), bid)
    print(f"  {message}")


def my_records_action():
    if not _require_login():
        return
    from services.borrow_service import borrow_service
    circulation = borrow_service.get_user_circulation(_student_id())
    if circulation is None:
        print("  Could not load your records due to a database error.")
        return
    headers = ["Book ID", "Title", "Author", "Borrowed", "Due", "Returned", "Status"]

    def rows(items, status_fn):
        return [[i["BookId"], i["BookName"], i["Auth"], i["BorrowTime"], i.get("due_date") or "-",
                 i.get("ReturnTime") or "-", status_fn(i)] for i in items]

    print("\n  -- Currently borrowed --")
    print_table(headers, rows(circulation["borrowed"],
                              lambda i: "OVERDUE" if i["overdue"] else "On loan"))
    print("\n  -- Reservations --")
    print_table(["Book ID", "Title", "Author", "Queue position", "", "", "Status"],
                [[i["BookId"], i["BookName"], i["Auth"], i["BookingState"], "", "", "Waiting"]
                 for i in circulation["reservations"]])
    print("\n  -- History (returned) --")
    print_table(headers, rows(circulation["history"], lambda i: "Returned"))


def run_user_menu():
    """Regular user menu. Administrators can reach it as well (regular user functions)."""
    options = [
        MenuOption("s", "Search books", search_books_action),
        MenuOption("b", "Borrow a book", borrow_action),
        MenuOption("r", "Return a book", return_action),
        MenuOption("v", "Reserve a book (queue)", reserve_action),
        MenuOption("c", "Cancel a reservation", cancel_reservation_action),
        MenuOption("h", "My borrowing history", my_records_action),
        MenuOption("t", "Book status / circulation", book_status_action),
    ]
    return run_menu(f"Regular User Menu - {auth_service.current_user.name}", options)
