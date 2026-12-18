"""Regular user menu: borrow, return, reserve and query."""
from cli.book_menu import book_status_action, search_books_action
from cli.menu import Menu, MenuOption
from cli.prompts import ask_validated, print_header, print_result, print_table
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from utils.validators import validator


def _current_id() -> str:
    return auth_service.current_user.studentId


def borrow_action():
    bid = ask_validated("Book ID to borrow: ", validator.validate_book_id)
    print_result(*borrow_service.borrow_book(_current_id(), bid))
    return None


def return_action():
    bid = ask_validated("Book ID to return: ", validator.validate_book_id)
    print_result(*borrow_service.return_book(_current_id(), bid))
    return None


def reserve_action():
    bid = ask_validated("Book ID to reserve: ", validator.validate_book_id)
    print_result(*borrow_service.reserve_book(_current_id(), bid))
    return None


def cancel_reservation_action():
    bid = ask_validated("Book ID of the reservation to cancel: ", validator.validate_book_id)
    print_result(*borrow_service.cancel_reservation(_current_id(), bid))
    return None


def my_records_action():
    sid = _current_id()
    print_header("Currently borrowed")
    print_table(
        borrow_service.get_user_loans(sid),
        [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
         ("DueDate", "Due date"), ("Status", "Status")],
    )
    print_header("Borrowing history")
    print_table(
        borrow_service.get_user_history(sid),
        [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("ReturnTime", "Returned")],
    )
    print_header("Reservations")
    print_table(
        borrow_service.get_user_reservations(sid),
        [("BookingState", "Queue number"), ("BookId", "Book ID"), ("BookName", "Title")],
    )
    return None


def logout_action():
    auth_service.logout()
    print("You have been logged out.")
    return "leave"


def make_user_menu() -> Menu:
    return Menu(
        "Regular User Menu",
        [
            MenuOption("1", "b", "Borrow a book", borrow_action),
            MenuOption("2", "r", "Return a book", return_action),
            MenuOption("3", "v", "Reserve a book (join queue)", reserve_action),
            MenuOption("4", "x", "Cancel a reservation", cancel_reservation_action),
            MenuOption("5", "q", "My records (loans, history, reservations)", my_records_action),
            MenuOption("6", "s", "Search books", search_books_action),
            MenuOption("7", "t", "Book status", book_status_action),
            MenuOption("8", "o", "Logout", logout_action),
        ],
        required_role="user",
    )
