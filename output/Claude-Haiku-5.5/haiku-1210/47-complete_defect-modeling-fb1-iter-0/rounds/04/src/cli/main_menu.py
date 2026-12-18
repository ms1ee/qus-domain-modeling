"""Top-level menu: login, registration, system information and help."""
from cli.admin_menu import admin_menu
from cli.console import MenuItem, pause, print_banner, prompt, prompt_new_password, prompt_password, run_menu
from cli.help_info import show_help_menu
from cli.user_menu import user_menu
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS, LOAN_PERIOD_DAYS, MAX_BORROW_LIMIT
from services.auth_service import auth_service
from services.statistics_service import statistics_service
from services.user_service import user_service
from utils.database import db_manager
from utils.validators import validator


def login_action():
    print("\n--- Login ---")
    sid = prompt("Student ID", validator.validate_student_id)
    password = prompt_password("Password")
    ok, message = auth_service.login(sid, password)
    print(f"  {message}")
    if not ok:
        pause()
        return None
    try:
        if auth_service.is_admin():
            admin_menu()
        else:
            user_menu()
    finally:
        auth_service.logout()
    print("  You have been logged out.")
    return None


def register_action():
    print("\n--- New account registration ---")
    sid = prompt("Student ID (letters/digits, max 20)", validator.validate_student_id)
    name = prompt("Name (max 20 characters)", validator.validate_name)
    password = prompt_new_password()
    tel = prompt("Contact phone/email (optional, Enter to skip)", validator.validate_contact,
                 allow_empty=True)
    ok, message = user_service.register_user(sid, name, password, tel or None)
    print(f"  {message}")
    if ok:
        print("  You can now log in from the main menu.")
    pause()
    return None


def system_information():
    print_banner("SYSTEM INFORMATION")
    connected = db_manager.test_connection()
    print(f"  Database mode     : {db_mode_manager.mode}")
    print(f"  Database file     : {db_manager.db_path}")
    print(f"  Connection status : {'OK' if connected else 'FAILED'}")
    print(f"  Log file          : {FILE_PATHS['log_file']}")
    print(f"  Charts directory  : {FILE_PATHS['charts_dir']}")
    print(f"  Backup directory  : {FILE_PATHS['backup_dir']}")
    print(f"  Loan rules        : max {MAX_BORROW_LIMIT} books, {LOAN_PERIOD_DAYS} days per loan")
    current = auth_service.current_user
    print(f"  Logged-in user    : {current.studentId if current else 'nobody'}")
    if connected:
        summary = statistics_service.get_summary()
        for label, key in (("Total books", "total_books"), ("Total users", "total_users"),
                           ("Active loans", "active_loans"), ("Reservations", "reservations"),
                           ("Total copies", "total_copies"), ("Available copies", "available_copies")):
            if key in summary:
                print(f"  {label:<18}: {summary[key]}")
        try:
            structure = db_manager.get_table_structure()
        except Exception:
            structure = {}
        for table, columns in structure.items():
            print(f"  Table '{table}':")
            for column in columns:
                pk = " PRIMARY KEY" if column["pk"] else ""
                print(f"     - {column['name']} {column['type']}{pk}")
    pause()
    return None


def main_menu():
    items = [
        MenuItem("1", "l", "Log in", login_action),
        MenuItem("2", "n", "Register new account", register_action),
        MenuItem("3", "i", "System information", system_information),
        MenuItem("4", "?", "Help", show_help_menu),
    ]
    return run_menu("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", items, back_label="Exit system")
