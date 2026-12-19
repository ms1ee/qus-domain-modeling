"""Regular user menu: borrow, return, reserve, search and personal circulation records."""

from cli.book_menu import search_books_interactive, show_book_status
from cli.console import ask, choose, confirm, print_info, print_table, print_title, report, run_guarded
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from utils.validators import validator

BORROWED_COLUMNS = [
    ("book_id", "Book ID"),
    ("book_name", "Title"),
    ("borrow_time", "Borrowed"),
    ("due_date", "Due date"),
    ("overdue", "Overdue"),
]
HISTORY_COLUMNS = [
    ("book_id", "Book ID"),
    ("book_name", "Title"),
    ("borrow_time", "Borrowed"),
    ("return_time", "Returned"),
]
RESERVED_COLUMNS = [
    ("book_id", "Book ID"),
    ("book_name", "Title"),
    ("reserved_on", "Reserved on"),
    ("queue", "Queue No."),
]


def borrow_flow(student_id):
    book_id = ask("Book ID", validate=validator.validate_book_id)
    report(*borrow_service.borrow_book(student_id, book_id))


def return_flow(student_id):
    book_id = ask("Book ID", validate=validator.validate_book_id)
    report(*borrow_service.return_book(student_id, book_id))


def reserve_flow(student_id):
    book_id = ask("Book ID", validate=validator.validate_book_id)
    report(*borrow_service.reserve_book(student_id, book_id))


def cancel_reservation_flow(student_id):
    book_id = ask("Book ID", validate=validator.validate_book_id)
    report(*borrow_service.cancel_reservation(student_id, book_id))


def show_records(student_id):
    data = borrow_service.get_user_circulation(student_id)
    if data is None:
        print_info("Unable to load circulation records right now.")
        return
    print_title(f"CURRENT LOANS ({len(data['borrowed'])})")
    print_table(data["borrowed"], BORROWED_COLUMNS)
    print_title(f"RESERVATIONS ({len(data['reserved'])})")
    print_table(data["reserved"], RESERVED_COLUMNS)
    print_title(f"PAST RECORDS ({len(data['history'])})")
    print_table(data["history"], HISTORY_COLUMNS)


def run_user_menu():
    if not auth_service.is_logged_in():
        print_info("Please log in first.")
        return
    while True:
        user = auth_service.current_user
        if user is None:
            return
        choice = choose(
            f"USER MENU - {user.name} ({user.student_id})",
            [
                ("1", "b", "Borrow a book"),
                ("2", "r", "Return a book"),
                ("3", "v", "Reserve an out-of-stock book"),
                ("4", "c", "Cancel a reservation"),
                ("5", "s", "Search books"),
                ("6", "m", "My circulation records"),
                ("7", "t", "Book status query"),
                ("0", "x", "Logout / back to previous menu"),
            ],
        )
        if choice == "0":
            return
        sid = user.student_id
        if choice == "1":
            run_guarded(borrow_flow, sid)
        elif choice == "2":
            run_guarded(return_flow, sid)
        elif choice == "3":
            run_guarded(reserve_flow, sid)
        elif choice == "4":
            run_guarded(cancel_reservation_flow, sid)
        elif choice == "5":
            run_guarded(search_books_interactive)
        elif choice == "6":
            run_guarded(show_records, sid)
        elif choice == "7":
            run_guarded(show_book_status)
        if choice != "0" and not confirm_continue():
            return


def confirm_continue():
    """Keep the user in the menu; the explicit return option is used to leave."""
    return True
