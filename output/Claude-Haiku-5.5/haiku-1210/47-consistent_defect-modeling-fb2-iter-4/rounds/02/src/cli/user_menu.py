"""Regular user menu and circulation actions (borrow, return, reserve, history)."""
from cli.book_menu import book_status_action, search_books_action
from cli.console import ask_valid, print_header, print_table, run_menu, show_result
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from utils.validators import validator


def _ask_student_id(allow_default=True):
    """Ask for the borrower's student ID. Enter reuses the logged-in ID when allowed."""
    current = auth_service.current_user
    if allow_default and current is not None:
        value = ask_valid(
            f"Student ID [Enter = {current.student_id}]",
            validator.validate_student_id,
            required=False,
        )
        return value or current.student_id
    return ask_valid("Student ID", validator.validate_student_id)


def borrow_action(allow_default=True):
    student_id = _ask_student_id(allow_default)
    book_id = ask_valid("Book ID", validator.validate_book_id)
    ok, msg = borrow_service.borrow_book(student_id, book_id)
    show_result(ok, msg)


def return_action(allow_default=True):
    student_id = _ask_student_id(allow_default)
    book_id = ask_valid("Book ID", validator.validate_book_id)
    ok, msg = borrow_service.return_book(student_id, book_id)
    show_result(ok, msg)


def reserve_action(allow_default=True):
    student_id = _ask_student_id(allow_default)
    book_id = ask_valid("Book ID", validator.validate_book_id)
    ok, msg = borrow_service.reserve_book(student_id, book_id)
    show_result(ok, msg)


def history_action(allow_default=True):
    student_id = _ask_student_id(allow_default)
    records = borrow_service.get_user_records(student_id)
    print_header(f"CIRCULATION HISTORY - {student_id}")

    print("Currently borrowed:")
    if records["borrowed"]:
        print_table(
            ["Book ID", "Title", "Borrowed on", "Due date", "Status"],
            [
                [r["book_id"], r["book_name"], r["borrow_time"], r["due_date"],
                 "OVERDUE" if r["overdue"] else "On loan"]
                for r in records["borrowed"]
            ],
        )
    else:
        print("  (none)")

    print("\nReservations (queue):")
    if records["reservations"]:
        print_table(
            ["Book ID", "Title", "Queue no."],
            [[r["book_id"], r["book_name"], r["booking_state"]] for r in records["reservations"]],
        )
    else:
        print("  (none)")

    print("\nPast records (returned):")
    if records["history"]:
        print_table(
            ["Book ID", "Title", "Borrowed on", "Returned on"],
            [[r["book_id"], r["book_name"], r["borrow_time"], r["return_time"] or "-"]
             for r in records["history"]],
        )
    else:
        print("  (none)")


def user_menu_options():
    return [
        ("1", "Borrow a book", borrow_action),
        ("2", "Return a book", return_action),
        ("3", "Reserve an out-of-stock book", reserve_action),
        ("4", "My circulation history", history_action),
        ("5", "Search books", search_books_action),
        ("6", "View book status", book_status_action),
    ]


def run_user_menu():
    """Regular user menu (also reachable by administrators)."""
    if not auth_service.is_logged_in():
        print("  Please log in first.")
        return
    run_menu("REGULAR USER MENU", user_menu_options())
