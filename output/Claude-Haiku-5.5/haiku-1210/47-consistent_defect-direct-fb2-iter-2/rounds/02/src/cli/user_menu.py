"""Regular user functions: borrow, return, reserve, query and history.

Also contains the registration flow, which is shared by the main and admin menus.
"""
from cli import book_menu
from cli.console import MenuOption, ask, collect_fields, login_required, print_rows, run_menu, show_result
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.validators import validator

HISTORY_COLUMNS = [
    ("BookId", "Book ID", 12), ("BookName", "Title", 24), ("BorrowTime", "Borrowed", 11),
    ("DueDate", "Due", 11), ("ReturnTime", "Returned", 11), ("Status", "Status", 13),
]
RESERVATION_COLUMNS = [
    ("BookId", "Book ID", 12), ("BookName", "Title", 24),
    ("QueueNo", "Queue #", 8), ("ReservedOn", "Reserved on", 11),
]


def _current_student_id():
    user = auth_service.current_user
    return user["StudentId"] if user else None


def _ask_book_id():
    return ask("Book ID", validator.validate_book_id)


@login_required
def borrow_flow(student_id=None):
    sid = student_id or _current_student_id()
    book_id = _ask_book_id()
    if book_id is None:
        return
    ok, msg = borrow_service.borrow_book(sid, book_id)
    show_result(ok, msg)


@login_required
def return_flow(student_id=None):
    sid = student_id or _current_student_id()
    book_id = _ask_book_id()
    if book_id is None:
        return
    ok, msg = borrow_service.return_book(sid, book_id)
    show_result(ok, msg)


@login_required
def reserve_flow(student_id=None):
    sid = student_id or _current_student_id()
    book_id = _ask_book_id()
    if book_id is None:
        return
    ok, msg = borrow_service.reserve_book(sid, book_id)
    show_result(ok, msg)


@login_required
def history_flow(student_id=None):
    sid = student_id or _current_student_id()
    history = borrow_service.get_user_history(sid)
    print(f"\n--- Currently borrowed ({len(history['borrowed'])}) ---")
    print_rows(history["borrowed"], HISTORY_COLUMNS)
    print(f"\n--- Past records ({len(history['returned'])}) ---")
    print_rows(history["returned"], HISTORY_COLUMNS)
    print(f"\n--- Reservations ({len(history['reservations'])}) ---")
    print_rows(history["reservations"], RESERVATION_COLUMNS)


def register_flow():
    """Interactive registration. Used by the main menu and the administrator menu."""
    values = collect_fields([
        ("sid", "Student ID (letters/digits, max 20)", validator.validate_student_id),
        ("name", "Name (max 20 characters)", validator.validate_name),
        ("password", "Password (6-40 characters)", validator.validate_password, False, True),
        ("confirm", "Confirm password", validator.validate_password, False, True),
        ("tel", "Contact phone/e-mail (optional, Enter to skip)", validator.validate_tel, True),
    ])
    if values is None:
        return
    if values["password"] != values["confirm"]:
        show_result(False, "The passwords do not match.")
        return
    ok, msg = user_service.register_user(values["sid"], values["name"], values["password"], values["tel"] or None)
    show_result(ok, msg)


@login_required
def run_user_menu():
    run_menu(
        f"User Menu - {auth_service.current_user['Name']}",
        [
            MenuOption("Borrow a book", borrow_flow, "b"),
            MenuOption("Return a book", return_flow, "r"),
            MenuOption("Reserve an out-of-stock book", reserve_flow, "v"),
            MenuOption("Query books and book status", book_menu.query_books_menu, "s"),
            MenuOption("My circulation history", history_flow, "h"),
        ],
        back_label="Logout",
        back_shortcut="x",
    )
