"""Main menu: login, registration, catalogue search, system information and help."""
from config.database_mode import db_mode_manager
from services.auth_service import auth_service
from services.user_service import user_service
from utils.database import PRD_TABLES, DatabaseError, db_manager
from utils.validators import validator
from cli import admin_menu, book_menu, user_menu
from cli.common import (
    print_error,
    print_header,
    print_info,
    print_success,
    prompt,
    prompt_password,
    read_password_confirmed,
    read_valid,
    run_menu,
)
from cli.help import show_help


def show_database_status():
    """Print the connection status and the structure of the PRD tables."""
    connected = db_manager.test_connection()
    print_info(f"Database mode : {db_mode_manager.current_mode}")
    print_info(f"Database file : {db_manager.db_path}")
    print_info(f"Connection    : {'OK' if connected else 'FAILED'}")
    if db_mode_manager.notice:
        print_info(db_mode_manager.notice)
    if not connected:
        return
    for table in PRD_TABLES:
        try:
            columns = db_manager.get_table_structure(table)
        except (DatabaseError, ValueError):
            print_error(f"Table '{table}' could not be read.")
            continue
        description = ", ".join(
            f"{col['name']} {col['type'] or ''}".strip() + (" PRIMARY KEY" if col["pk"] else "")
            for col in columns
        )
        print_info(f"Table {table}: {description}")


def show_system_info():
    print_header("System Information")
    show_database_status()
    try:
        totals = {
            "Books": db_manager.table_count("book"),
            "Users": db_manager.table_count("user"),
            "Circulation records": db_manager.table_count("user_book"),
        }
        for label, value in totals.items():
            print_info(f"{label:<20}: {value}")
    except DatabaseError:
        print_error("Statistics are unavailable.")
    user = auth_service.current_user
    print_info(f"Logged in as  : {user.student_id if user else 'nobody (guest)'}")
    print_info("Operation log : logs/operation.log")
    print_info("System log    : logs/system.log")


def handle_login():
    print_header("User Login")
    student_id = prompt("Student ID: ")
    password = prompt_password("Password: ")
    ok, message = auth_service.login(student_id, password)
    if not ok:
        print_error(message)
        return None
    print_success(message)
    user = auth_service.current_user
    if user.is_administrator:
        result = admin_menu.run_admin_menu()
    else:
        result = user_menu.run_user_menu(back_result="logout")
    return "exit" if result == "exit" else None


def handle_register():
    print_header("User Registration")
    student_id = read_valid("Student ID (letters/digits, max 20): ", validator.validate_student_id)
    name = read_valid("Name: ", validator.validate_name)
    password = read_password_confirmed("Password (6-40 characters): ")
    tel = read_valid("Contact (phone or e-mail, optional): ", validator.validate_tel)
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    if ok:
        print_success(message)
    else:
        print_error(message)
    return None


def handle_catalog():
    return book_menu.search_flow()


def run_main_menu():
    """Run the entry menu until the user exits."""
    items = [
        ("l", "Login", handle_login),
        ("r", "Register a new account", handle_register),
        ("c", "Search the book catalogue", handle_catalog),
        ("s", "System information", show_system_info),
        ("h", "Help information", show_help),
        ("e", "Exit system", lambda: "exit"),
    ]
    return run_menu("LIBRARY MANAGEMENT SYSTEM - Main Menu", items, back_result="exit", back_label="Exit system")
