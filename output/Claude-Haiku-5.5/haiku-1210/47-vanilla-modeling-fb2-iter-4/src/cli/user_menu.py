"""Regular user menu: borrow, return, reserve, search and query."""
from cli.book_menu import book_status_flow, search_books_flow
from cli.menu import (
    BACK,
    Menu,
    MenuItem,
    ask_text,
    pause,
    print_error,
    print_header,
    print_info,
    print_success,
    require_login,
)
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from utils.validators import validator


def _fit(text, width):
    text = "" if text is None else str(text)
    return text if len(text) <= width else text[: width - 2] + ".."


def _report(ok, msg):
    if ok:
        print_success(msg)
    else:
        print_error(msg)


def _current_id():
    return auth_service.current_user.student_id


def borrow_flow():
    if not require_login():
        return None
    book_id = ask_text("Book ID to borrow", validator.validate_book_id)
    if book_id is None:
        return None
    _report(*borrow_service.borrow_book(_current_id(), book_id))
    return None


def return_flow():
    if not require_login():
        return None
    book_id = ask_text("Book ID to return", validator.validate_book_id)
    if book_id is None:
        return None
    _report(*borrow_service.return_book(_current_id(), book_id))
    return None


def reserve_flow():
    if not require_login():
        return None
    book_id = ask_text("Book ID to reserve", validator.validate_book_id)
    if book_id is None:
        return None
    _report(*borrow_service.reserve_book(_current_id(), book_id))
    return None


def cancel_reservation_flow():
    if not require_login():
        return None
    book_id = ask_text("Book ID of the reservation to cancel", validator.validate_book_id)
    if book_id is None:
        return None
    _report(*borrow_service.cancel_reservation(_current_id(), book_id))
    return None


def _print_loans(title, loans, mode):
    print(f"\n--- {title} ({len(loans)}) ---")
    if not loans:
        print("  (none)")
        return
    for loan in loans:
        if mode == "borrow":
            state = "OVERDUE" if loan.is_overdue else "on time"
            print(f"  {loan.book_id:<12} {_fit(loan.book_name, 26):<26} borrowed {loan.borrow_time}  "
                  f"due {loan.due_date}  [{state}]")
        elif mode == "reserve":
            print(f"  {loan.book_id:<12} {_fit(loan.book_name, 26):<26} queue position #{loan.booking_state}")
        elif mode == "ready":
            print(f"  {loan.book_id:<12} {_fit(loan.book_name, 26):<26} available now - you may borrow it")
        else:
            print(f"  {loan.book_id:<12} {_fit(loan.book_name, 26):<26} borrowed {loan.borrow_time}  "
                  f"returned {loan.return_time}")


def history_flow():
    if not require_login():
        return None
    data = borrow_service.get_user_circulation(_current_id())
    if data is None:
        print_error("Unable to load circulation records right now.")
        return None
    print_header("MY CIRCULATION HISTORY")
    _print_loans("CURRENTLY BORROWED", data["borrowing"], "borrow")
    _print_loans("RESERVATION QUEUE", data["reservations"], "reserve")
    _print_loans("READY TO BORROW", data["ready"], "ready")
    _print_loans("PAST RECORDS (RETURNED)", data["history"], "history")
    pause()
    return None


def run_user_menu():
    if not require_login():
        return None
    menu = Menu("REGULAR USER MENU", [
        MenuItem("1", "o", "Borrow a book", borrow_flow),
        MenuItem("2", "r", "Return a book", return_flow),
        MenuItem("3", "v", "Reserve an out-of-stock book", reserve_flow),
        MenuItem("4", "x", "Cancel a reservation", cancel_reservation_flow),
        MenuItem("5", "s", "Search books", search_books_flow),
        MenuItem("6", "t", "Book status", book_status_flow),
        MenuItem("7", "i", "My circulation history", history_flow),
        MenuItem("0", "l", "Logout", lambda: BACK),
    ])
    menu.run()
    return None
