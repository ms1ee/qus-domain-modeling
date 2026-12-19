"""Regular user functions: borrow, return, reserve and query. Also used by administrators."""
from cli.book_menu import book_status_flow, search_books_flow
from cli.console import LOGOUT, Menu, ask_valid, banner, pause, print_table, show_result
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from utils.validators import validator


def _current():
    return auth_service.current_user


def borrow_flow():
    banner("BORROW A BOOK")
    user = _current()
    book_id = ask_valid("Book ID to borrow (/cancel to abort): ", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.borrow_book(user.student_id, book_id)
    show_result(ok, message)
    pause()


def return_flow():
    banner("RETURN A BOOK")
    user = _current()
    history = borrow_service.get_user_history(user.student_id)
    print("Your current loans:")
    print_table(["Book ID", "Title", "Borrow Date", "Due Date", "Overdue"],
                [[r["BookId"], r["BookName"], r["BorrowTime"], r["due_date"],
                  "YES" if r["overdue"] else "no"] for r in history["borrowing"]])
    if not history["borrowing"]:
        pause()
        return
    book_id = ask_valid("Book ID to return (/cancel to abort): ", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.return_book(user.student_id, book_id)
    show_result(ok, message)
    pause()


def reserve_flow():
    banner("RESERVE A BOOK")
    user = _current()
    book_id = ask_valid("Book ID to reserve (/cancel to abort): ", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.reserve_book(user.student_id, book_id)
    show_result(ok, message)
    pause()


def cancel_reservation_flow():
    banner("CANCEL A RESERVATION")
    user = _current()
    book_id = ask_valid("Book ID of the reservation to cancel (/cancel to abort): ",
                        validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.cancel_reservation(user.student_id, book_id)
    show_result(ok, message)
    pause()


def reservation_menu():
    menu = Menu(
        "RESERVATIONS",
        [
            ("r", "Reserve an out-of-stock book", reserve_flow),
            ("c", "Cancel a reservation", cancel_reservation_flow),
        ],
        help_topic="user",
    )
    return menu.run()


def my_records_flow():
    banner("MY CIRCULATION RECORDS")
    history = borrow_service.get_user_history(_current().student_id)
    print("Currently borrowed:")
    print_table(["Book ID", "Title", "Borrow Date", "Due Date", "Overdue"],
                [[r["BookId"], r["BookName"], r["BorrowTime"], r["due_date"],
                  "YES" if r["overdue"] else "no"] for r in history["borrowing"]])
    print("\nReservations:")
    print_table(["Book ID", "Title", "Queue Position"],
                [[r["BookId"], r["BookName"], r["queue_position"]] for r in history["reservations"]])
    print("\nReturned (past records):")
    print_table(["Book ID", "Title", "Borrow Date", "Return Date"],
                [[r["BookId"], r["BookName"], r["BorrowTime"], r["ReturnTime"]]
                 for r in history["returned"]])
    pause()


def query_menu():
    menu = Menu(
        "QUERY",
        [
            ("m", "My borrowing records", my_records_flow),
            ("s", "Search books", search_books_flow),
            ("i", "Book status and circulation", book_status_flow),
        ],
        help_topic="user",
    )
    return menu.run()


def user_menu():
    user = _current()
    menu = Menu(
        f"USER MENU - {user.name} ({user.student_id})",
        [
            ("w", "Borrow a book", borrow_flow),
            ("r", "Return a book", return_flow),
            ("v", "Reservations (reserve / cancel)", reservation_menu),
            ("q", "Query records and books", query_menu),
            ("l", "Logout", lambda: LOGOUT),
        ],
        help_topic="user",
        back_label="Back (logs out)",
    )
    return menu.run()
