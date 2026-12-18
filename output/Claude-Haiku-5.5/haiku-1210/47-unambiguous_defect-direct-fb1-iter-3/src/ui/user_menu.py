"""Regular user menu (also reachable by administrators)."""
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from ui.console import (
    BOOK_COLUMNS,
    HISTORY_COLUMNS,
    LOAN_COLUMNS,
    RESERVATION_COLUMNS,
    ask,
    ask_yes_no,
    print_header,
    print_table,
    run_menu,
    show_result,
)
from utils.validators import validator

SEARCH_TYPES = {"1": "title", "2": "author", "3": "category", "4": "book_id", "5": "publisher"}


def _current_id():
    if not auth_service.is_logged_in():
        print("Access denied: please log in first.")
        return None
    return auth_service.current_student_id()


def _borrow():
    sid = _current_id()
    if sid is None:
        return
    bid = ask("Book ID", validator_func=validator.validate_book_id)
    ok, msg = borrow_service.borrow_book(sid, bid)
    show_result(ok, msg)


def _return():
    sid = _current_id()
    if sid is None:
        return
    bid = ask("Book ID to return", validator_func=validator.validate_book_id)
    ok, msg = borrow_service.return_book(sid, bid)
    show_result(ok, msg)


def _reserve():
    sid = _current_id()
    if sid is None:
        return
    bid = ask("Book ID to reserve", validator_func=validator.validate_book_id)
    ok, msg = borrow_service.reserve_book(sid, bid)
    show_result(ok, msg)


def _cancel_reservation():
    sid = _current_id()
    if sid is None:
        return
    bid = ask("Book ID of the reservation to cancel", validator_func=validator.validate_book_id)
    ok, msg = borrow_service.cancel_reservation(sid, bid)
    show_result(ok, msg)


def _keyword_ok(value):
    if len(value) > 30:
        return False, "Keyword must be at most 30 characters."
    return True, ""


def _choice_ok(value):
    if value not in SEARCH_TYPES:
        return False, "Please enter a number from 1 to 5."
    return True, ""


def search_books_interactive():
    """Multi-condition book search shared by user and admin menus."""
    print("Search by: [1] Title (fuzzy)  [2] Author (exact)  [3] Category (exact)"
          "  [4] Book ID (exact)  [5] Publisher (exact)")
    choice = ask("Choose search type (1-5)", validator_func=_choice_ok)
    keyword = ask("Keyword", validator_func=_keyword_ok)
    results = book_service.search_books(**{SEARCH_TYPES[choice]: keyword})
    print(f"Found {len(results)} book(s).")
    print_table(results, BOOK_COLUMNS)


def show_book_status(show_borrowers=False):
    bid = ask("Book ID", validator_func=validator.validate_book_id)
    info = book_service.get_book_status(bid)
    if info is None:
        print(f"No book found with ID '{bid}'.")
        return
    print_header(f"BOOK STATUS: {info['BookName']}")
    print(f"Book ID        : {info['BookId']}")
    print(f"Author         : {info['Auth']}")
    print(f"Category       : {info['Category'] or '-'}")
    print(f"Publisher      : {info['Publisher'] or '-'}")
    print(f"Published      : {info['PublishTime'] or '-'}")
    print(f"Total copies   : {info['NumStorage']}")
    print(f"Available      : {info['NumCanBorrow']}")
    print(f"Reserved       : {info['NumBookinged']}")
    print(f"Times borrowed : {info['times_borrowed']}")
    if show_borrowers:
        print("\nCurrent loans:")
        print_table(info["loans"], [("StudentId", "Student ID"), ("Name", "Name"),
                                    ("BorrowTime", "Borrow date")])
        print("\nReservation queue:")
        print_table(info["reservations"], [("QueueNo", "Queue #"), ("StudentId", "Student ID"),
                                           ("Name", "Name")])
    else:
        print(f"Reservation queue length: {len(info['reservations'])}")


def _history():
    sid = _current_id()
    if sid is None:
        return
    history = borrow_service.get_user_history(sid)
    print_header("CURRENTLY BORROWED")
    print_table(history["borrowed"], HISTORY_COLUMNS)
    print_header("RESERVATIONS")
    print_table(history["reserved"], HISTORY_COLUMNS)
    print_header("PAST RECORDS (RETURNED)")
    print_table(history["returned"], HISTORY_COLUMNS)


def _book_status():
    if _current_id() is None:
        return
    show_book_status(show_borrowers=False)


def _search():
    if _current_id() is None:
        return
    search_books_interactive()


def run_user_menu():
    if not auth_service.is_logged_in():
        print("Access denied: please log in first.")
        return
    options = [
        ("1", "bw", "Borrow a book", _borrow),
        ("2", "rt", "Return a book", _return),
        ("3", "rs", "Reserve an out-of-stock book", _reserve),
        ("4", "cr", "Cancel a reservation", _cancel_reservation),
        ("5", "sb", "Search books", _search),
        ("6", "my", "My circulation history", _history),
        ("7", "bs", "Book status", _book_status),
    ]
    user = auth_service.current_user or {}
    title = f"USER MENU - {user.get('Name', '')} ({user.get('StudentId', '')})"
    run_menu(title, options, back_label="Logout")
