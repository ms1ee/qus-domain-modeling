"""Regular user menu: borrow, return, reservations, queries and personal records."""
from cli import book_menu
from cli.io_utils import ask, ensure_logged_in, print_table
from cli.menu import Menu, MenuItem
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from utils.validators import validator

CURRENT_COLUMNS = [
    ("BookId", "Book ID", 14), ("BookName", "Title", 26), ("BorrowTime", "Borrowed", 11),
    ("DueDate", "Due date", 11), ("Overdue", "Overdue", 8),
]
HISTORY_COLUMNS = [
    ("BookId", "Book ID", 14), ("BookName", "Title", 26), ("BorrowTime", "Borrowed", 11),
    ("ReturnTime", "Returned", 11),
]
QUEUE_COLUMNS = [
    ("BookId", "Book ID", 14), ("BookName", "Title", 26), ("BookingState", "Queue no.", 10),
]


def _current_sid():
    return auth_service.current_user["StudentId"]


def borrow_action():
    bid = ask("Book ID to borrow", validator.validate_book_id)
    _, message = borrow_service.borrow_book(_current_sid(), bid)
    print(message)


def return_action():
    bid = ask("Book ID to return", validator.validate_book_id)
    _, message = borrow_service.return_book(_current_sid(), bid)
    print(message)


def reserve_action():
    bid = ask("Book ID to reserve", validator.validate_book_id)
    _, message = borrow_service.reserve_book(_current_sid(), bid)
    print(message)


def cancel_reservation_action():
    bid = ask("Book ID of the reservation to cancel", validator.validate_book_id)
    _, message = borrow_service.cancel_reservation(_current_sid(), bid)
    print(message)


def my_records_action():
    data = borrow_service.get_user_circulation(_current_sid())
    print("\n-- Currently borrowed --")
    print_table(data["current"], CURRENT_COLUMNS)
    print("\n-- Reservation queue --")
    print_table(data["reservations"], QUEUE_COLUMNS)
    print("\n-- Past records (returned) --")
    print_table(data["history"], HISTORY_COLUMNS)


def run_reservation_menu():
    if not ensure_logged_in():
        return
    items = [
        MenuItem("r", "Reserve a book", reserve_action),
        MenuItem("c", "Cancel a reservation", cancel_reservation_action),
    ]
    Menu("Reservations", items).run()


def run_user_menu():
    if not ensure_logged_in():
        return
    user = auth_service.current_user
    items = [
        MenuItem("b", "Borrow a book", borrow_action),
        MenuItem("t", "Return a book", return_action),
        MenuItem("v", "Reservations (reserve / cancel)", run_reservation_menu),
        MenuItem("s", "Search books", book_menu.search_books_action),
        MenuItem("k", "Book status", book_menu.book_status_action),
        MenuItem("m", "My circulation records", my_records_action),
    ]
    Menu(f"User Menu - {user['Name']} ({user['StudentId']})", items, back_label="Logout").run()
