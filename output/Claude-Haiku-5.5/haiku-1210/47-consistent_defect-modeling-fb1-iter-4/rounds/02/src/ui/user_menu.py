"""Regular user menu and the shared circulation/query flows used by administrators too."""

from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from ui.console import (Menu, MenuItem, ask, ask_password, pause, print_book_detail,
                        print_book_table, print_loan_table, print_result, print_section,
                        print_title, read_input)
from ui.help import show_help_menu
from utils.validators import validator


def _resolve_student_id():
    """Ask for a student ID. Enter = the logged-in user. Regular users may only act on their own ID."""
    current = auth_service.current_user
    text = read_input("Student ID (Enter = yourself): ")
    if not text:
        if current is None:
            print("  A student ID is required.")
            return None
        return current.student_id
    ok, error = validator.validate_student_id(text)
    if not ok:
        print(f"  Invalid input: {error}")
        return None
    if current is not None and not current.admin and text != current.student_id:
        print("  Regular users can only operate on their own student ID.")
        return None
    return text


def borrow_flow():
    print_section("Borrow a book")
    sid = _resolve_student_id()
    if sid is None:
        pause()
        return
    bid = ask("Book ID (! to cancel): ", validator.validate_book_id)
    ok, message = borrow_service.borrow_book(sid, bid)
    print_result(ok, message)
    pause()


def return_flow():
    print_section("Return a book")
    sid = _resolve_student_id()
    if sid is None:
        pause()
        return
    bid = ask("Book ID (! to cancel): ", validator.validate_book_id)
    ok, message = borrow_service.return_book(sid, bid)
    print_result(ok, message)
    pause()


def reserve_flow():
    print_section("Reserve a book (queue for unavailable books)")
    sid = _resolve_student_id()
    if sid is None:
        pause()
        return
    bid = ask("Book ID (! to cancel): ", validator.validate_book_id)
    ok, message = borrow_service.reserve_book(sid, bid)
    print_result(ok, message)
    pause()


def cancel_reservation_flow():
    print_section("Cancel a reservation")
    sid = _resolve_student_id()
    if sid is None:
        pause()
        return
    bid = ask("Book ID (! to cancel): ", validator.validate_book_id)
    ok, message = borrow_service.cancel_reservation(sid, bid)
    print_result(ok, message)
    pause()


def search_flow():
    print_section("Search books (leave a field empty to skip it)")
    title = ask("Title keyword (fuzzy match): ", optional=True)
    author = ask("Author (exact match): ", optional=True)
    category = ask("Category (exact match): ", optional=True)
    book_id = ask("Book ID (exact match): ", optional=True)
    publisher = ask("Publisher (exact match): ", optional=True)
    if not any([title, author, category, book_id, publisher]):
        print("  Please enter at least one search condition.")
        pause()
        return
    results = book_service.search_books(title=title or None, author=author or None,
                                        category=category or None, book_id=book_id or None,
                                        publisher=publisher or None)
    print()
    print_book_table(results)
    print(f"\n  {len(results)} book(s) found.")
    pause()


def book_status_flow():
    print_section("Book status query")
    bid = ask("Book ID (! to cancel): ", validator.validate_book_id)
    status = book_service.get_book_status(bid)
    if status is None:
        print("  Book not found.")
        pause()
        return
    print()
    print_book_detail(status["book"])
    print("\n  Active loans:")
    print_loan_table(status["active_loans"])
    print("\n  Reservation queue:")
    print_loan_table(status["reservations"])
    pause()


def history_flow():
    print_section("Circulation history")
    sid = _resolve_student_id()
    if sid is None:
        pause()
        return
    history = borrow_service.get_user_history(sid)
    if history is None:
        print("  Could not load the circulation history.")
        pause()
        return
    print("\n  Currently borrowed:")
    print_loan_table(history["borrowed"])
    print("\n  Reservations:")
    print_loan_table(history["reserved"])
    print("\n  Past returns:")
    print_loan_table(history["returned"])
    pause()


def change_password_flow():
    print_section("Change my password")
    current = auth_service.current_user
    if current is None:
        print("  You must be logged in.")
        pause()
        return
    while True:
        new_password = ask_password("New password (6-32 characters): ", validator.validate_password)
        confirm_password = ask_password("Confirm new password: ")
        if new_password != confirm_password:
            print("  Passwords do not match. Try again.")
            continue
        break
    ok, message = user_service.update_user(current.student_id, password=new_password)
    print_result(ok, message)
    pause()


def build_user_menu():
    return Menu(
        "REGULAR USER MENU",
        [
            MenuItem("1", "b", "Borrow a book", borrow_flow),
            MenuItem("2", "t", "Return a book", return_flow),
            MenuItem("3", "v", "Reserve a book", reserve_flow),
            MenuItem("4", "c", "Cancel a reservation", cancel_reservation_flow),
            MenuItem("5", "f", "Search books", search_flow),
            MenuItem("6", "i", "Book status query", book_status_flow),
            MenuItem("7", "m", "My circulation history", history_flow),
            MenuItem("8", "p", "Change my password", change_password_flow),
            MenuItem("9", "x", "Exit system", lambda: "exit"),
        ],
        footer_label="Logout (back to main menu)",
        help_func=show_help_menu,
    )


def show_user_menu():
    return build_user_menu().show()
