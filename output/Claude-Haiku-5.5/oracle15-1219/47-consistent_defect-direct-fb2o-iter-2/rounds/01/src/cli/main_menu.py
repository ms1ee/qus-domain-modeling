"""Top-level main menu: login, registration, login-free borrowing, search, system information and exit."""

from cli import admin_menu, book_menu, user_menu
from cli.console import ask, choose, confirm, print_error, print_success, print_title, pause, report, run_guarded
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.statistics_service import statistics_service
from services.user_service import user_service
from utils.database import db_manager
from utils.validators import validator


def login_flow():
    print_title("USER LOGIN")
    student_id = ask("Student ID", validate=validator.validate_student_id)
    password = ask("Password", secret=True)
    ok, message = auth_service.login(student_id, password)
    if not ok:
        print_error(message)
        return
    print_success(message)
    try:
        if auth_service.is_admin():
            admin_menu.run_admin_menu()
        else:
            user_menu.run_user_menu()
    finally:
        auth_service.logout()


def register_flow():
    print_title("NEW USER REGISTRATION")
    student_id = ask("Student ID (1-30 letters/digits)", validate=validator.validate_student_id)
    if user_service.get_user_by_id(student_id) is not None:
        print_error(f"Student ID '{student_id}' is already registered.")
        return
    name = ask("Name (1-20 characters)", validate=validator.validate_name)
    password = ask("Password (6-40 characters)", validate=validator.validate_password, secret=True)
    confirm_password = ask("Confirm password", secret=True)
    if confirm_password != password:
        print_error("The passwords do not match. Registration cancelled.")
        return
    tel = ask("Contact (phone or e-mail)", validate=validator.validate_contact, optional=True)
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    report(ok, message)


def borrow_without_login_flow():
    """Borrowing needs no login: the borrower is identified by the student ID entered."""
    print_title("BORROW A BOOK (no login required)")
    student_id = ask("Borrower student ID", validate=validator.validate_student_id)
    book_id = ask("Book ID", validate=validator.validate_book_id)
    report(*borrow_service.borrow_book(student_id, book_id))


def system_information():
    print_title("SYSTEM INFORMATION")
    print(f"Database mode : {db_mode_manager.mode or 'unknown'}")
    print(f"Database file : {db_manager.db_path}")
    print(f"Connection    : {'Connected' if db_manager.test_connection() else 'Connection failed'}")
    summary = statistics_service.get_summary()
    if summary is None:
        print_error("Unable to read statistics from the database.")
    else:
        print(f"Books         : {summary['total_books']}")
        print(f"Users         : {summary['total_users']}")
        print(f"Active loans  : {summary['active_loans']}")
        print(f"Reservations  : {summary['active_reservations']}")
    print(f"Log directory : {FILE_PATHS['log_dir']}")
    print(f"Backup folder : {FILE_PATHS['backup_dir']}")
    print(f"Chart folder  : {FILE_PATHS['chart_dir']}")
    print("Version       : 1.0.0")
    pause()


def run_main_menu():
    while True:
        choice = choose(
            "MAIN MENU - Library Management System",
            [
                ("1", "l", "User login"),
                ("2", "n", "New user registration"),
                ("3", "b", "Borrow a book (no login required)"),
                ("4", "s", "Search book catalogue (no login needed)"),
                ("5", "i", "System information"),
                ("0", "x", "Exit system"),
            ],
        )
        if choice == "1":
            run_guarded(login_flow)
        elif choice == "2":
            run_guarded(register_flow)
        elif choice == "3":
            run_guarded(borrow_without_login_flow)
        elif choice == "4":
            run_guarded(book_menu.search_books_interactive)
        elif choice == "5":
            run_guarded(system_information)
        elif choice == "0":
            if confirm("Are you sure you want to exit the system?"):
                return
