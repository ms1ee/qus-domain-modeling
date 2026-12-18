"""Circulation menus: borrowing, returning, reserving and personal history.

Regular users always act on their own student ID. Administrators enter the student ID.
"""
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from ui.book_menu import run_search_menu, show_book_status
from ui.console import MenuItem, ask_field, print_result, run_menu
from ui.formatters import print_records
from utils.validators import validator


def _student_for_action() -> str:
    user = auth_service.current_user
    if user is None:
        raise RuntimeError("No user is logged in.")
    if user.is_administrator():
        return ask_field("Student ID", validator.validate_student_id)
    print(f"  Acting as your account: {user.student_id}")
    return user.student_id


def borrow_action():
    sid = _student_for_action()
    bid = ask_field("Book ID", validator.validate_book_id)
    ok, msg = borrow_service.borrow_book(sid, bid)
    print_result(ok, msg)


def return_action():
    sid = _student_for_action()
    bid = ask_field("Book ID", validator.validate_book_id)
    ok, msg = borrow_service.return_book(sid, bid)
    print_result(ok, msg)


def reserve_action():
    sid = _student_for_action()
    bid = ask_field("Book ID", validator.validate_book_id)
    ok, msg = borrow_service.reserve_book(sid, bid)
    print_result(ok, msg)


def history_action():
    sid = _student_for_action()
    print_records("Currently borrowed", borrow_service.get_active_loans(sid))
    print_records("Reservations", borrow_service.get_reservations(sid))
    print_records("Past records", borrow_service.get_history(sid))


def overdue_action():
    print_records("Overdue loans (all users)", borrow_service.get_overdue_loans(), show_student=True)


def run_user_dashboard():
    """Menu for regular users (also reachable by administrators as 'Regular user functions')."""
    run_menu("USER MENU", [
        MenuItem("1", "o", "Borrow a book", borrow_action),
        MenuItem("2", "n", "Return a book", return_action),
        MenuItem("3", "v", "Reserve an out-of-stock book", reserve_action),
        MenuItem("4", "y", "My circulation history", history_action),
        MenuItem("5", "q", "Search books", run_search_menu),
        MenuItem("6", "t", "Book status", show_book_status),
    ], back_label="Logout")


def run_circulation_management():
    run_menu("CIRCULATION MANAGEMENT", [
        MenuItem("1", "o", "Borrow a book for a student", borrow_action),
        MenuItem("2", "n", "Return a book for a student", return_action),
        MenuItem("3", "v", "Reserve a book for a student", reserve_action),
        MenuItem("4", "y", "View a student's circulation history", history_action),
        MenuItem("5", "z", "List overdue loans", overdue_action),
        MenuItem("6", "t", "Book status", show_book_status),
    ])
