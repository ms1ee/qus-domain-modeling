"""Regular user menus: borrow, return, reserve and query."""

from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from ui.book_menu import print_book_status, search_books_menu
from ui.console import ask, choose, pause, print_table, print_title
from utils.validators import validator

USER_OPTIONS = [
    ("1", "Borrow a book", "o"),
    ("2", "Return a book", "n"),
    ("3", "Reserve a book", "v"),
    ("4", "Query information", "y"),
    ("0", "Back to previous menu", None),
]

RESERVE_OPTIONS = [
    ("1", "Reserve a book", "r"),
    ("2", "Cancel a reservation", "c"),
    ("0", "Back", None),
]

QUERY_OPTIONS = [
    ("1", "Search books (multi-condition)", "s"),
    ("2", "My circulation history", "m"),
    ("3", "Book status details", "d"),
    ("0", "Back", None),
]

LOAN_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed on"),
    ("DueDate", "Due date"), ("Status", "Status"),
]
RESERVATION_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("BookingState", "Queue No."),
]
HISTORY_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed on"),
    ("ReturnTime", "Returned on"),
]


def _student_id():
    user = auth_service.current_user
    return user["StudentId"] if user else None


def run_user_menu():
    """Regular user menu. Works for any logged-in account."""
    if auth_service.current_user is None:
        print("Please log in first.")
        return
    while True:
        user = auth_service.current_user
        if user is None:
            return
        choice = choose(f"USER MENU - {user['Name']} ({user['StudentId']})", USER_OPTIONS)
        if choice in ("0", "b"):
            return
        if choice == "1":
            borrow_flow()
        elif choice == "2":
            return_flow()
        elif choice == "3":
            reserve_menu()
        elif choice == "4":
            query_menu()


def borrow_flow():
    print_title("BORROW BOOK")
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.borrow_book(_student_id(), book_id)
    print(message)
    pause()


def return_flow():
    print_title("RETURN BOOK")
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.return_book(_student_id(), book_id)
    print(message)
    pause()


def reserve_menu():
    while True:
        choice = choose("RESERVATION", RESERVE_OPTIONS)
        if choice in ("0", "b"):
            return
        if choice == "1":
            print_title("RESERVE BOOK")
            book_id = ask("Book ID", validator.validate_book_id)
            if book_id is None:
                continue
            ok, message = borrow_service.reserve_book(_student_id(), book_id)
            print(message)
            pause()
        elif choice == "2":
            print_title("CANCEL RESERVATION")
            book_id = ask("Book ID", validator.validate_book_id)
            if book_id is None:
                continue
            ok, message = borrow_service.cancel_reservation(_student_id(), book_id)
            print(message)
            pause()


def query_menu():
    while True:
        choice = choose("QUERY", QUERY_OPTIONS)
        if choice in ("0", "b"):
            return
        if choice == "1":
            search_books_menu()
        elif choice == "2":
            show_my_history()
        elif choice == "3":
            print_title("BOOK STATUS")
            book_id = ask("Book ID", validator.validate_book_id)
            if book_id is None:
                continue
            status = book_service.get_book_status(book_id)
            if status is None:
                print("Book not found.")
            else:
                print_book_status(status)
            pause()


def show_my_history():
    data = borrow_service.get_user_circulation(_student_id())
    print_title("CURRENT LOANS")
    print_table(data["borrowed"], LOAN_COLUMNS)
    print_title("MY RESERVATIONS")
    print_table(data["reservations"], RESERVATION_COLUMNS)
    print_title("RETURN HISTORY")
    print_table(data["history"], HISTORY_COLUMNS)
    pause()
