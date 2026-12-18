"""Top-level main menu: login, registration, public search, system information and help."""
from cli.admin_menu import run_admin_menu
from cli.common import ExitRequested, ask_valid, read_password, read_input, run_menu
from cli.help_info import show_help_overview
from cli.user_menu import run_user_menu
from cli.views import collect_new_user, print_system_information, search_books_interactive
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.validators import validator


def login_flow():
    print("\n-- User login --")
    sid = ask_valid("Student ID (or /cancel)", validator.validate_student_id)
    if sid is None:
        return
    password = read_password("Password (or /cancel): ")
    if password is None:
        return
    ok, msg = auth_service.login(sid, password)
    print(msg)
    if not ok:
        return
    try:
        if auth_service.is_admin():
            run_admin_menu()
        else:
            run_user_menu()
    finally:
        auth_service.logout()


def register_flow():
    print("\n-- New account registration --")
    fields = collect_new_user()
    if fields is None:
        return
    ok, msg = user_service.register_user(*fields)
    print(msg)


def quick_borrow_flow():
    """Borrowing identifies the borrower by the entered student ID; login is not required."""
    print("\n-- Borrow a book (no login; identified by student ID) --")
    sid = ask_valid("Student ID (or /cancel)", validator.validate_student_id)
    if sid is None:
        return
    bid = ask_valid("Book ID (or /cancel)", validator.validate_book_id)
    if bid is None:
        return
    ok, msg = borrow_service.borrow_book(sid, bid)
    print(msg)


def exit_system():
    raise ExitRequested()


def run_main_menu():
    options = [
        ("1", "l", "User login"),
        ("2", "r", "Register new account"),
        ("3", "s", "Search books (no login)"),
        ("4", "b", "Borrow book (no login, enter student ID)"),
        ("5", "i", "System information"),
        ("6", "h", "Help information"),
        ("0", "x", "Exit system"),
    ]
    handlers = {
        "1": login_flow,
        "2": register_flow,
        "3": search_books_interactive,
        "4": quick_borrow_flow,
        "5": print_system_information,
        "6": show_help_overview,
        "0": exit_system,
    }
    run_menu("Library Management System - Main Menu", options, handlers, help_func=show_help_overview)
