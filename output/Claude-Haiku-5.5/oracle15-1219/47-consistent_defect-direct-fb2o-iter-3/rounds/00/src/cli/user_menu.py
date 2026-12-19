"""Regular user menu: borrow, return, reservation and query functions."""
from cli.menu import (
    BOOK_COLUMNS,
    BOOK_HEADERS,
    MenuItem,
    print_header,
    print_table,
    prompt_valid,
    run_menu,
    show_result,
)
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from utils.validators import validator


def _current_id() -> str:
    return auth_service.current_user["StudentId"]


def _optional(message, validate):
    return prompt_valid(message, validate, optional=True)


def borrow_action():
    book_id = prompt_valid("Book ID to borrow: ", validator.validate_book_id)
    show_result(borrow_service.borrow_book(_current_id(), book_id))


def return_action():
    book_id = prompt_valid("Book ID to return: ", validator.validate_book_id)
    show_result(borrow_service.return_book(_current_id(), book_id))


def reserve_action():
    book_id = prompt_valid("Book ID to reserve: ", validator.validate_book_id)
    show_result(borrow_service.reserve_book(_current_id(), book_id))


def cancel_reservation_action():
    book_id = prompt_valid("Book ID of reservation to cancel: ", validator.validate_book_id)
    show_result(borrow_service.cancel_reservation(_current_id(), book_id))


def search_action():
    print("Leave a field empty to skip it. Title search is a partial (fuzzy) match.")
    title = _optional("Title keyword: ", validator.validate_keyword)
    author = _optional("Author (exact): ", validator.validate_author)
    category = _optional("Category (exact): ", validator.validate_category)
    book_id = _optional("Book ID (exact): ", validator.validate_book_id)
    publisher = _optional("Publisher (exact): ", validator.validate_publisher)
    if all(value is None for value in (title, author, category, book_id, publisher)):
        print("  ! Please provide at least one search condition.")
        return
    rows = book_service.search_books(title=title, author=author, category=category,
                                     book_id=book_id, publisher=publisher)
    print_table(rows, BOOK_COLUMNS, BOOK_HEADERS)
    print(f"  {len(rows)} book(s) found.")


def status_action():
    book_id = prompt_valid("Book ID: ", validator.validate_book_id)
    status = book_service.get_book_status(book_id)
    if status is None:
        print("[FAILED] Book not found or the database is unavailable.")
        return
    book = status["book"]
    print_header(f"BOOK STATUS - {book['BookName']}")
    fields = (
        ("Book ID", "BookId"), ("Title", "BookName"), ("Author", "Auth"), ("Category", "Category"),
        ("Publisher", "Publisher"), ("Publication date", "PublishTime"), ("Total stock", "NumStorage"),
        ("Available", "NumCanBorrow"), ("Reservations", "NumBookinged"),
    )
    for label, key in fields:
        value = book[key] if book[key] not in (None, "") else "-"
        print(f"  {label:<17}: {value}")
    print("\n  Currently on loan:")
    print_table(status["on_loan"], ["StudentId", "BorrowTime"], ["Student ID", "Borrowed on"])
    print("\n  Reservation queue:")
    print_table(status["reservations"], ["QueueNumber", "StudentId"], ["Queue No.", "Student ID"])
    print(f"\n  Total borrow records: {status['times_borrowed']}")


def history_action():
    records = borrow_service.get_user_records(_current_id())
    if records is None:
        print("[FAILED] Could not load your records (database unavailable).")
        return
    print_header("MY CIRCULATION HISTORY")
    print("Currently borrowed:")
    print_table(records["borrowed"], ["BookId", "BookName", "BorrowTime", "DueDate", "Overdue"],
                ["Book ID", "Title", "Borrowed", "Due", "Overdue"])
    print("\nReservations:")
    print_table(records["reservations"], ["BookId", "BookName", "BookingState"],
                ["Book ID", "Title", "Queue No."])
    print("\nPast records (returned):")
    print_table(records["history"], ["BookId", "BookName", "BorrowTime", "ReturnTime"],
                ["Book ID", "Title", "Borrowed", "Returned"])


def reserve_menu():
    run_menu("RESERVATION QUEUE", [
        MenuItem("Reserve an out-of-stock book", "n", reserve_action),
        MenuItem("Cancel my reservation", "c", cancel_reservation_action),
    ], back_label="Back")


def query_menu():
    run_menu("QUERY", [
        MenuItem("Search books", "s", search_action),
        MenuItem("Book status and circulation", "t", status_action),
        MenuItem("My circulation history", "h", history_action),
    ], back_label="Back")


def run_user_menu():
    user = auth_service.current_user
    run_menu(
        f"USER MENU - {user['Name']} ({user['StudentId']})",
        [
            MenuItem("Borrow a book", "b", borrow_action),
            MenuItem("Return a book", "r", return_action),
            MenuItem("Reservation queue", "v", reserve_menu),
            MenuItem("Query books and records", "q", query_menu),
        ],
        back_label="Back to main menu",
    )
