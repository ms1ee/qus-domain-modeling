"""Main menu: login, registration, system information and role-based menu entry."""
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS
from cli.admin_menu import run_admin_menu
from cli.console import ask, print_header, press_enter, run_menu
from cli.user_menu import register_flow, run_user_menu
from services.auth_service import auth_service
from utils.database import DatabaseError, TABLE_ORDER, db_manager


def login_flow():
    print_header("USER LOGIN")
    student_id = ask("Student ID (or 'b' to cancel): ")
    if student_id.lower() == "b":
        return
    password = ask("Password: ")
    ok, message = auth_service.login(student_id, password)
    print(f"  {message}")
    if not ok:
        press_enter()
        return
    try:
        if auth_service.is_admin():
            run_admin_menu()
        else:
            run_user_menu()
    finally:
        auth_service.logout()
        print("  You have logged out.")


def show_system_information():
    print_header("SYSTEM INFORMATION")
    print(f"  Database mode    : {db_mode_manager.mode}")
    print(f"  Database file    : {db_manager.db_path}")
    print(f"  Connection status: {'OK' if db_manager.test_connection() else 'FAILED'}")
    for name in TABLE_ORDER:
        try:
            columns = db_manager.get_table_structure(name)
            described = ", ".join(f"{col['name']} {col['type']}" for col in columns)
            print(f"  Table '{name}': {described}")
        except (DatabaseError, ValueError) as exc:
            print(f"  Table '{name}': unavailable ({exc})")
    print(f"  Log file         : {FILE_PATHS['log_file']}")
    print(f"  Chart directory  : {FILE_PATHS['chart_dir']}")
    print(f"  Backup directory : {FILE_PATHS['backup_dir']}")
    press_enter()


def run_main_menu():
    run_menu("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", [
        ("1", "l", "User login", login_flow),
        ("2", "r", "User registration", register_flow),
        ("3", "i", "System information", show_system_information),
    ], exit_label="Exit system")
