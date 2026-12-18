"""Main menu: login, registration, system information, help and exit."""

from config.database_mode import db_mode_manager
from config.settings import APP_NAME, APP_VERSION
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from ui.admin_menu import registration_form, run_admin_menu
from ui.console import ask, ask_password, choose, confirm, pause, print_title
from ui.help import show_help_menu
from ui.user_menu import run_user_menu
from utils.database import DatabaseError, db_manager
from utils.validators import validator

MAIN_OPTIONS = [
    ("1", "Login", "l"),
    ("2", "Register a new account", "r"),
    ("3", "System information", "s"),
    ("4", "Help information", None),
    ("0", "Exit system", "e"),
]


def run_main_menu():
    """Top-level loop. Returns when the user chooses to exit."""
    while True:
        choice = choose(f"MAIN MENU - {APP_NAME}", MAIN_OPTIONS)
        if choice == "1":
            handle_login()
        elif choice == "2":
            registration_form()
        elif choice == "3":
            show_system_information()
            pause()
        elif choice == "4":
            show_help_menu()
        elif choice == "0":
            if confirm("Exit the system?"):
                print("Thank you for using the library system. Goodbye!")
                return
        elif choice == "b":
            print("You are already at the main menu.")


def handle_login():
    print_title("LOGIN")
    sid = ask("Student ID", validator.validate_student_id)
    if sid is None:
        return
    password = ask_password("Password")
    if password is None:
        return
    ok, message = auth_service.login(sid, password)
    print(message)
    if not ok:
        pause()
        return
    try:
        if auth_service.is_admin():
            run_admin_menu()
        else:
            run_user_menu()
    finally:
        auth_service.logout()
        print("You have been logged out.")


def _print_table_structure(table):
    try:
        columns = db_manager.get_table_structure(table)
    except (DatabaseError, ValueError):
        print(f"  Could not read the structure of table '{table}'.")
        return
    print(f"  Table '{table}' ({len(columns)} columns):")
    for column in columns:
        flags = []
        if column["pk"]:
            flags.append("PRIMARY KEY")
        if column["notnull"]:
            flags.append("NOT NULL")
        print(f"     {column['name']:<14} {column['type'] or '-':<14} {' '.join(flags)}")


def show_system_information():
    print_title("SYSTEM INFORMATION")
    print(f"  Application     : {APP_NAME} v{APP_VERSION}")
    print(f"  Database mode   : {db_mode_manager.mode}")
    print(f"  Database file   : {db_manager.db_path}")
    status = "CONNECTED" if db_manager.test_connection() else "UNAVAILABLE"
    print(f"  Connection      : {status}")
    for table in ("user", "book", "user_book"):
        print()
        _print_table_structure(table)
    print()
    print(f"  Registered users: {user_service.count_users()}")
    print(f"  Books in catalog: {book_service.count_books()}")
