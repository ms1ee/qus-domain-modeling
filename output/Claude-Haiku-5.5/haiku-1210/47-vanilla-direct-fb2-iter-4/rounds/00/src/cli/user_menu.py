"""Regular-user functions: borrow, return, reserve and query (also available to administrators)."""
from cli.book_menu import book_status_flow, search_books_flow
from cli.console import (
    EXIT_MENU,
    Menu,
    print_header,
    print_table,
    pause,
    read_choice,
    read_valid,
    show_result,
)
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from utils.validators import validator


def _student_id():
    return str(auth_service.current_user.get("StudentId"))


def borrow_flow():
    print_header("Borrow a Book")
    book_id = read_valid("Book ID: ", validator.validate_book_id)
    ok, message = borrow_service.borrow_book(_student_id(), book_id)
    show_result(ok, message)


def return_flow():
    print_header("Return a Book")
    book_id = read_valid("Book ID: ", validator.validate_book_id)
    ok, message = borrow_service.return_book(_student_id(), book_id)
    show_result(ok, message)


def reserve_flow():
    print_header("Reserve or Cancel a Reservation")
    print("  [1] Reserve an out-of-stock book")
    print("  [2] Cancel my reservation")
    choice = read_choice("Select: ")
    if choice not in ("1", "2"):
        show_result(False, "Invalid selection.")
        return
    book_id = read_valid("Book ID: ", validator.validate_book_id)
    if choice == "1":
        ok, message = borrow_service.reserve_book(_student_id(), book_id)
    else:
        ok, message = borrow_service.cancel_reservation(_student_id(), book_id)
    show_result(ok, message)


def my_history_flow():
    print_header("My Circulation History")
    data = borrow_service.get_user_circulation(_student_id())
    print("  Currently borrowed:")
    print_table(data["borrowed"], [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed On"),
                                   ("DueDate", "Due Date"), ("Overdue", "Overdue")])
    print("\n  Current reservations:")
    print_table(data["reserved"], [("BookId", "Book ID"), ("BookName", "Title"),
                                   ("QueuePosition", "Queue No.")])
    print("\n  Past records (returned):")
    print_table(data["returned"], [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed On"),
                                   ("ReturnTime", "Returned On")])
    pause()


def build_query_menu():
    return Menu("Query Center", [
        ("s", "Search books", search_books_flow),
        ("d", "Book status and details", book_status_flow),
        ("m", "My circulation history", my_history_flow),
    ])


def logout_flow():
    auth_service.logout()
    print("\n  You have been logged out.")
    return EXIT_MENU


def user_function_options():
    """The four regular-user functions shared by regular users and administrators."""
    return [
        ("l", "Borrow a book", borrow_flow),
        ("r", "Return a book", return_flow),
        ("v", "Reserve or cancel a reservation", reserve_flow),
        ("f", "Query center (search, status, history)", lambda: build_query_menu().run()),
    ]


def build_user_menu():
    """Menu shown to regular users after login."""
    return Menu("Regular User Menu", user_function_options() + [("x", "Log out", logout_flow)])


def build_account_menu():
    """Regular-user functions available to administrators under 'My account'."""
    return Menu("My Account Functions", user_function_options())
</antml_placeholder>
