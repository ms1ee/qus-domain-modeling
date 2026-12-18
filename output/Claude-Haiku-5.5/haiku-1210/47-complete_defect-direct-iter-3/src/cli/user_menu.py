"""Regular user menu: borrow, return, reserve and query. Also used by administrators."""
from cli.book_menu import book_status_flow, search_books_flow
from cli.console import ask_text, choose, pause, print_section, print_table, safe_call, show_result
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from utils.validators import validator

HISTORY_COLUMNS = [
    ("BookId", "Book ID"),
    ("BookName", "Title"),
    ("BorrowTime", "Borrowed"),
    ("DueDate", "Due"),
    ("Overdue", "Overdue"),
    ("ReturnTime", "Returned"),
]
RESERVATION_COLUMNS = [
    ("BookId", "Book ID"),
    ("BookName", "Title"),
    ("QueueNumber", "Queue No."),
    ("BorrowTime", "Reserved on"),
]


def run_user_menu():
    """Loop over the user menu until the user goes back or logs out."""
    while auth_service.is_logged_in():
        user = auth_service.current_user
        choice = choose(
            f"USER MENU - {user['Name']} ({user['StudentId']})",
            [
                ("b", "Borrow a book", "borrow"),
                ("e", "Return a book", "return"),
                ("v", "Reserve an unavailable book", "reserve"),
                ("c", "Cancel a reservation", "cancel"),
                ("s", "Search books", "search"),
                ("t", "Book status", "status"),
                ("m", "My circulation history", "history"),
                ("o", "Logout", "logout"),
            ],
            back_label="Back",
        )
        if choice is None:
            return
        student_id = user["StudentId"]
        if choice == "logout":
            auth_service.logout()
            print("You have been logged out.")
            return
        if choice == "borrow":
            safe_call(borrow_flow, student_id)
        elif choice == "return":
            safe_call(return_flow, student_id)
        elif choice == "reserve":
            safe_call(reserve_flow, student_id)
        elif choice == "cancel":
            safe_call(cancel_flow, student_id)
        elif choice == "search":
            safe_call(search_books_flow)
        elif choice == "status":
            safe_call(book_status_flow)
        elif choice == "history":
            safe_call(history_flow, student_id)


def _ask_book_id():
    return ask_text("Book ID", validate=validator.validate_book_id)


def borrow_flow(student_id):
    print_section("Borrow a book")
    book_id = _ask_book_id()
    if book_id is None:
        return
    ok, message = borrow_service.borrow_book(student_id, book_id)
    show_result(ok, message)


def return_flow(student_id):
    print_section("Return a book")
    book_id = _ask_book_id()
    if book_id is None:
        return
    ok, message = borrow_service.return_book(student_id, book_id)
    show_result(ok, message)


def reserve_flow(student_id):
    print_section("Reserve a book")
    book_id = _ask_book_id()
    if book_id is None:
        return
    ok, message = borrow_service.reserve_book(student_id, book_id)
    show_result(ok, message)


def cancel_flow(student_id):
    print_section("Cancel a reservation")
    book_id = _ask_book_id()
    if book_id is None:
        return
    ok, message = borrow_service.cancel_reservation(student_id, book_id)
    show_result(ok, message)


def history_flow(student_id):
    history = borrow_service.get_user_history(student_id)
    print_section(f"Currently borrowed ({len(history['current'])})")
    print_table(history["current"], HISTORY_COLUMNS)
    print_section(f"Reservations ({len(history['reservations'])})")
    print_table(history["reservations"], RESERVATION_COLUMNS)
    print_section(f"Past records ({len(history['past'])})")
    print_table(history["past"], HISTORY_COLUMNS)
    pause()
