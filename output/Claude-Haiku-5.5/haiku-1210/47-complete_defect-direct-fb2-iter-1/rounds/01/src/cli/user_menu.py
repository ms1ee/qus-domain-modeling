"""Regular user menu (also reachable by administrators as 'regular user functions')."""
from cli import book_menu, help_menu
from cli.console import (
    ask,
    ask_password,
    format_loans,
    guarded,
    print_result,
    print_section,
    print_table,
    require_login,
    show_menu,
)
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.validators import validator

USER_OPTIONS = [
    ("borrow", "b", "Borrow a book"),
    ("return", "r", "Return a book"),
    ("reserve", "e", "Reserve an out-of-stock book"),
    ("cancel_reservation", "c", "Cancel a reservation"),
    ("records", "m", "My borrowing records"),
    ("search", "s", "Search books"),
    ("status", "t", "Book status and circulation details"),
    ("password", "p", "Change my password"),
    ("help", "h", "Help"),
]

RECORD_LOAN_COLUMNS = [
    ("BookId", "Book ID", 12),
    ("BookName", "Title", 24),
    ("BorrowTime", "Borrowed", 11),
    ("DueDate", "Due", 11),
    ("OverdueText", "Overdue", 8),
]
RECORD_RESERVATION_COLUMNS = [
    ("QueueNumber", "Queue #", 8),
    ("BookId", "Book ID", 12),
    ("BookName", "Title", 24),
    ("BorrowTime", "Requested", 11),
]
RECORD_HISTORY_COLUMNS = [
    ("BookId", "Book ID", 12),
    ("BookName", "Title", 24),
    ("BorrowTime", "Borrowed", 11),
    ("ReturnTime", "Returned", 11),
]


def _sid():
    return auth_service.current_student_id()


@guarded
def borrow_action():
    if not require_login():
        return
    book_id = ask("Book ID to borrow", validator.validate_book_id)
    ok, message = borrow_service.borrow_book(_sid(), book_id)
    print_result(ok, message)


@guarded
def return_action():
    if not require_login():
        return
    book_id = ask("Book ID to return", validator.validate_book_id)
    ok, message = borrow_service.return_book(_sid(), book_id)
    print_result(ok, message)


@guarded
def reserve_action():
    if not require_login():
        return
    book_id = ask("Book ID to reserve", validator.validate_book_id)
    ok, message = borrow_service.reserve_book(_sid(), book_id)
    print_result(ok, message)


@guarded
def cancel_reservation_action():
    if not require_login():
        return
    book_id = ask("Book ID of the reservation to cancel", validator.validate_book_id)
    ok, message = borrow_service.cancel_reservation(_sid(), book_id)
    print_result(ok, message)


@guarded
def records_action():
    if not require_login():
        return
    records = borrow_service.get_user_records(_sid())
    print_section("Currently borrowed")
    print_table(format_loans(records["borrowing"]), RECORD_LOAN_COLUMNS)
    print_section("Reservation queue")
    print_table(records["reservations"], RECORD_RESERVATION_COLUMNS)
    print_section("History (returned books)")
    print_table(records["history"], RECORD_HISTORY_COLUMNS)


@guarded
def change_password_action():
    if not require_login():
        return
    password = ask_password("New password", validator.validate_password)
    confirm_password = ask_password("Confirm new password")
    if password != confirm_password:
        print_result(False, "The passwords do not match.")
        return
    ok, message = user_service.update_user(_sid(), password=password)
    print_result(ok, message)


def run_user_menu(back_label="Logout"):
    """Show the regular user menu until the user logs out or goes back."""
    if not require_login():
        return
    actions = {
        "borrow": borrow_action,
        "return": return_action,
        "reserve": reserve_action,
        "cancel_reservation": cancel_reservation_action,
        "records": records_action,
        "search": book_menu.search_books_flow,
        "status": book_menu.book_status_flow,
        "password": change_password_action,
        "help": help_menu.run_help_menu,
    }
    while True:
        if not auth_service.is_logged_in():
            return
        title = f"USER MENU - {auth_service.current_user['Name']}"
        choice = show_menu(title, USER_OPTIONS, back_label=back_label)
        if choice == "back":
            return
        action = actions.get(choice)
        if action is not None:
            action()
