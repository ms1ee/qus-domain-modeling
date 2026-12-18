"""Main menu: login, registration, system information, help and exit."""
from config.database_mode import db_mode_manager
from config.settings import BORROW_LIMIT, FILE_PATHS, LOAN_DAYS
from services.auth_service import auth_service
from ui.admin_menus import admin_main_menu
from ui.console import (ask_password, ask_valid, print_error, print_info, print_section,
                        print_success, print_table)
from ui.help_text import show_help
from ui.menu import MenuItem, run_menu
from ui.user_menus import register_flow, user_main_menu
from utils.database import DatabaseError, db_manager
from utils.validators import validator


def login_flow():
    print_section("Login")
    student_id = ask_valid("Student ID", validator.validate_student_id)
    password = ask_password("Password")
    ok, message = auth_service.login(student_id, password)
    if not ok:
        print_error(message)
        return
    print_success(message)
    try:
        if auth_service.is_admin():
            admin_main_menu()
        else:
            user_main_menu()
    finally:
        auth_service.logout()


def system_info_flow():
    print_section("System information")
    print(f"  Database mode : {db_mode_manager.mode}")
    print(f"  Database file : {db_manager.db_path}")
    print(f"  Connection    : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"  Chart folder  : {FILE_PATHS['chart_dir']}")
    print(f"  Backup folder : {FILE_PATHS['backup_dir']}")
    print(f"  Log file      : {FILE_PATHS['log_file']}")
    print(f"  Loan period   : {LOAN_DAYS} days (borrow limit {BORROW_LIMIT} books)")
    try:
        structure = db_manager.describe_tables()
    except DatabaseError as exc:
        print_error(str(exc))
        return
    print_section("Table structure")
    for table, columns in structure.items():
        print(f"\n  Table: {table}")
        rows = [[c["name"], c["type"], c["notnull"], c["dflt_value"], c["pk"]] for c in columns]
        print_table(["Column", "Type", "NotNull", "Default", "PK"], rows)
    print_info("Administrator account 'admin' is created on first start (change its password).")


def main_menu():
    items = [
        MenuItem(key="1", label="Login", action=login_flow, shortcut="l"),
        MenuItem(key="2", label="Register a new account", action=register_flow, shortcut="r"),
        MenuItem(key="3", label="System information", action=system_info_flow, shortcut="i"),
        MenuItem(key="4", label="Help information", action=show_help, shortcut="g"),
    ]
    run_menu("LIBRARY MANAGEMENT SYSTEM", items, back_label="Exit system")
