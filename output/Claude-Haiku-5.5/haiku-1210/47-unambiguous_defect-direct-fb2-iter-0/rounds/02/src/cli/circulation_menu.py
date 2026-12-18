"""Circulation menus: regular user functions and administrator circulation management."""
from cli.book_menu import book_management_menu  # noqa: F401  (keeps menu package cohesive)
from cli.book_menu import search_books_flow, show_book_status
from cli.common import (MenuItem, ask_valid, pause, print_header, print_table,
                        run_menu, show_result)
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from utils.validators import validator


def _current_student_id():
    user = auth_service.current_user
    return user["StudentId"] if user else None


def _ask_student_and_book():
    sid = ask_valid("Student ID", validator.validate_student_id)
    if sid is None:
        return None
    bid = ask_valid("Book ID", validator.validate_book_id)
    if bid is None:
        return None
    return sid, bid


def _borrow_for(student_id):
    bid = ask_valid("Book ID", validator.validate_book_id)
    if bid is None:
        return
    ok, msg = borrow_service.borrow_book(student_id, bid)
    show_result(ok, msg)
    pause()


def _return_for(student_id):
    bid = ask_valid("Book ID", validator.validate_book_id)
    if bid is None:
        return
    ok, msg = borrow_service.return_book(student_id, bid)
    show_result(ok, msg)
    pause()


def _reserve_for(student_id):
    bid = ask_valid("Book ID", validator.validate_book_id)
    if bid is None:
        return
    ok, msg = borrow_service.reserve_book(student_id, bid)
    show_result(ok, msg)
    pause()


def _show_history(student_id):
    print_header("MY CIRCULATION HISTORY")
    history = borrow_service.get_user_history(student_id)
    if history is None:
        show_result(False, "Circulation history is unavailable right now.")
        pause()
        return
    print("\n  Current loans:")
    print_table(["Book ID", "Title", "Borrowed", "Due date", "Status"],
                [[l["BookId"], l["BookName"], l["BorrowTime"], l["DueDate"],
                  "OVERDUE" if l["Overdue"] else "On loan"] for l in history["current_loans"]])
    print("\n  Reservations:")
    print_table(["Book ID", "Title", "Queue #"],
                [[r["BookId"], r["BookName"], r["BookingState"]] for r in history["reservations"]])
    print("\n  Past records (returned):")
    print_table(["Book ID", "Title", "Borrowed", "Returned"],
                [[r["BookId"], r["BookName"], r["BorrowTime"], r["ReturnTime"]]
                 for r in history["past_records"]])
    pause()


def _active_loans_flow():
    print_header("ACTIVE LOANS")
    loans = borrow_service.get_active_loans()
    overdue = sum(1 for loan in loans if loan["Overdue"])
    print_table(["Book ID", "Title", "Student ID", "Name", "Borrowed", "Due date", "Status"],
                [[l["BookId"], l["BookName"], l["StudentId"], l["Name"], l["BorrowTime"],
                  l["DueDate"], "OVERDUE" if l["Overdue"] else "On loan"] for l in loans])
    print(f"\n  Total loans: {len(loans)}   Overdue: {overdue}")
    pause()


def _queues_flow():
    print_header("RESERVATION QUEUES")
    queues = borrow_service.get_reservation_queues()
    print_table(["Book ID", "Title", "Queue #", "Student ID", "Name"],
                [[q["BookId"], q["BookName"], q["QueuePosition"], q["StudentId"], q["Name"]]
                 for q in queues])
    pause()


def _admin_cancel_flow():
    pair = _ask_student_and_book()
    if pair is None:
        return
    ok, msg = borrow_service.cancel_reservation(*pair)
    show_result(ok, msg)
    pause()


def _admin_borrow_flow():
    pair = _ask_student_and_book()
    if pair is None:
        return
    ok, msg = borrow_service.borrow_book(*pair)
    show_result(ok, msg)
    pause()


def _admin_return_flow():
    pair = _ask_student_and_book()
    if pair is None:
        return
    ok, msg = borrow_service.return_book(*pair)
    show_result(ok, msg)
    pause()


def _admin_reserve_flow():
    pair = _ask_student_and_book()
    if pair is None:
        return
    ok, msg = borrow_service.reserve_book(*pair)
    show_result(ok, msg)
    pause()


def user_functions_menu():
    """Regular user menu (also reachable by administrators)."""
    student_id = _current_student_id()
    if student_id is None:
        show_result(False, "Please log in first.")
        return None
    items = [
        MenuItem("1", "b", "Borrow a book", lambda: _borrow_for(_current_student_id())),
        MenuItem("2", "r", "Return a book", lambda: _return_for(_current_student_id())),
        MenuItem("3", "v", "Reserve a book (join queue)", lambda: _reserve_for(_current_student_id())),
        MenuItem("4", "f", "Search books", search_books_flow),
        MenuItem("5", "m", "My circulation history", lambda: _show_history(_current_student_id())),
        MenuItem("6", "k", "Book status", lambda: show_book_status()),
    ]
    return run_menu(f"REGULAR USER MENU - {auth_service.current_user['Name']}", items,
                    exit_label="Logout" if auth_service.is_admin() is False else "Back")


def circulation_management_menu():
    items = [
        MenuItem("1", "b", "Borrow a book for a user", _admin_borrow_flow),
        MenuItem("2", "r", "Return a book for a user", _admin_return_flow),
        MenuItem("3", "v", "Reserve a book for a user", _admin_reserve_flow),
        MenuItem("4", "x", "Cancel a user's reservation", _admin_cancel_flow),
        MenuItem("5", "l", "List active loans (overdue flagged)", _active_loans_flow),
        MenuItem("6", "q", "View reservation queues", _queues_flow),
        MenuItem("7", "k", "Book status and details", lambda: show_book_status()),
    ]
    return run_menu("CIRCULATION MANAGEMENT", items, exit_label="Back")
