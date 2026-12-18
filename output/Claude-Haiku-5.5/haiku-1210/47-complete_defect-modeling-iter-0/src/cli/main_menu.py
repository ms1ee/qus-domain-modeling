"""Top-level main menu: login, registration, system information and help."""
import os

from cli.admin_menu import run_admin_menu
from cli.console import ask_new_password, ask_password, ask_valid, print_header, print_table, run_menu
from cli.help import show_help_menu
from cli.user_menu import run_user_menu
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.validators import validator


def run_main_menu():
    items = [
        (1, "l", "Login", login_flow),
        (2, "rg", "Register a new account", register_flow),
        (3, "in", "System information", show_system_info),
        (4, "h", "Help", show_help_menu),
    ]
    run_menu("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", items, back_label="Exit system", back_shortcut="q")


def login_flow():
    print_header("Login")
    student_id = ask_valid("Student ID: ", validator.validate_student_id)
    password = ask_password("Password: ")
    ok, message = auth_service.login(student_id, password)
    print(f"  {message}")
    if not ok:
        return
    if auth_service.current_user.is_administrator:
        run_admin_menu()
    else:
        run_user_menu()
    auth_service.logout()
    print("  You have been logged out.")


def register_flow():
    print_header("New User Registration")
    student_id = ask_valid("Student ID (letters/digits, max 20): ", validator.validate_student_id)
    name = ask_valid("Name (1-20 characters): ", validator.validate_name)
    password = ask_new_password()
    tel = ask_valid("Contact (phone/e-mail, optional - Enter to skip): ", validator.validate_contact, optional=True)
    ok, message = user_service.register_user(student_id, name, password, tel)
    print(f"  {message}")


def show_system_info():
    print_header("System Information")
    print(f"  Database mode : {db_mode_manager.current_mode}")
    print(f"  Database file : {db_manager.db_path}")
    print(f"  Log file      : {os.path.join(FILE_PATHS['log_dir'], 'system.log')}")
    print(f"  Connection    : {'OK' if db_manager.test_connection() else 'FAILED'}")
    for table in ("user", "book", "user_book"):
        try:
            columns = db_manager.get_table_structure(table)
        except DatabaseError as exc:
            print(f"  Table '{table}': unavailable ({exc})")
            continue
        print(f"  Table '{table}' structure:")
        print_table(
            ["Column", "Type", "NotNull", "Default", "PK"],
            [[c["name"], c["type"], c["notnull"], c["dflt_value"], c["pk"]] for c in columns],
        )
    try:
        print(f"  Registered users : {user_service.count_users()}")
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM book")
        print(f"  Books in catalogue: {rows[0]['c'] if rows else 0}")
    except DatabaseError as exc:
        print(f"  Statistics unavailable: {exc}")
    print(f"  Available books (copies): {len(book_service.get_all_books())} title(s)")
