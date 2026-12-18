"""Regular user menu: borrow, return, reserve, records and queries."""
from cli.book_query import search_books_interactive, show_book_status_interactive
from cli.console import (MenuItem, ask_password, ask_valid, ensure_login, print_header,
                         print_table, run_menu, show_result, confirm)
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.reservation_service import reservation_service
from services.user_service import user_service
from utils.validators import validator


def _borrow_action():
    user = ensure_login()
    if user is None:
        return None
    book_id = ask_valid("Book ID (Enter to cancel): ", validator.validate_book_id, allow_cancel=True)
    if book_id is None:
        return None
    show_result(borrow_service.borrow_book(user.studentId, book_id))
    return None


def _return_action():
    user = ensure_login()
    if user is None:
        return None
    book_id = ask_valid("Book ID to return (Enter to cancel): ", validator.validate_book_id, allow_cancel=True)
    if book_id is None:
        return None
    show_result(borrow_service.return_book(user.studentId, book_id))
    return None


def _reserve_action():
    user = ensure_login()
    if user is None:
        return None
    book_id = ask_valid("Book ID to reserve (Enter to cancel): ", validator.validate_book_id, allow_cancel=True)
    if book_id is None:
        return None
    show_result(reservation_service.reserve_book(user.studentId, book_id))
    return None


def _cancel_reservation_action():
    user = ensure_login()
    if user is None:
        return None
    book_id = ask_valid("Book ID of the reservation (Enter to cancel): ", validator.validate_book_id,
                        allow_cancel=True)
    if book_id is None:
        return None
    show_result(reservation_service.cancel_reservation(user.studentId, book_id))
    return None


def _my_records_action():
    user = ensure_login()
    if user is None:
        return None
    circ = borrow_service.get_user_circulation(user.studentId)
    print_header("Currently borrowed books")
    print_table(["Book ID", "Title", "Borrow date", "Due date", "Status"],
                [[r["BookId"], r["BookName"], r["BorrowTime"], r["due_date"],
                  "OVERDUE" if r["overdue"] else "On loan"] for r in circ["borrowing"]])
    print_header("Reservations")
    print_table(["Book ID", "Title", "Queue number"],
                [[r["BookId"], r["BookName"], r["BookingState"]] for r in circ["reservations"]])
    print_header("Past records")
    print_table(["Book ID", "Title", "Borrow date", "Return date"],
                [[r["BookId"], r["BookName"], r["BorrowTime"], r["ReturnTime"]] for r in circ["history"]])
    return None


def _change_password_action():
    user = ensure_login()
    if user is None:
        return None
    new_password = ask_password("New password: ", "Confirm new password: ")
    if not confirm("Change your password?"):
        print("  Password change cancelled.")
        return None
    show_result(user_service.update_user(user.studentId, password=new_password))
    return None


def run_user_menu() -> None:
    user = auth_service.current_user
    if user is None:
        print("  [!] Please log in first.")
        return
    items = [
        MenuItem(("1", "l"), "Borrow a book", _borrow_action),
        MenuItem(("2", "r"), "Return a book", _return_action),
        MenuItem(("3", "v"), "Reserve an out-of-stock book", _reserve_action),
        MenuItem(("4", "c"), "Cancel a reservation", _cancel_reservation_action),
        MenuItem(("5", "m"), "My circulation records", _my_records_action),
        MenuItem(("6", "s"), "Search books", search_books_interactive),
        MenuItem(("7", "i"), "Book status query", show_book_status_interactive),
        MenuItem(("8", "p"), "Change my password", _change_password_action),
    ]
    run_menu(f"User Menu - {user.name} ({user.studentId})", items)
