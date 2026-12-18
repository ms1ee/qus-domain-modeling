"""Main menu: login, registration, system information, help and exit."""

from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui.admin_menu import run_admin_menu
from ui.console import ExitProgram, pause, print_header, prompt_text, read_input
from ui.help_menu import show_help
from ui.menu import MenuItem, run_menu
from ui.user_menu import run_user_menu
from utils.database import db_manager
from utils.validators import validator


def run_main_menu():
    items = [
        MenuItem("Login", _login, "l"),
        MenuItem("Register a new account", _register, "r"),
        MenuItem("System information", _system_info, "i"),
        MenuItem("Help", show_help),
        MenuItem("Exit system", _exit, "x"),
    ]
    run_menu("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", items, back_label="Exit system")


def _exit():
    raise ExitProgram()


def _login():
    print_header("LOGIN")
    student_id = prompt_text("Student ID", validate=validator.validate_student_id, max_length=20)
    # Only check that a password was entered: strength rules apply to new passwords only.
    password = prompt_text("Password", max_length=64)
    ok, message = auth_service.login(student_id, password)
    print(message)
    if not ok:
        return
    try:
        if auth_service.is_admin():
            run_admin_menu()
        else:
            run_user_menu()
    finally:
        auth_service.logout()
        print("You have been logged out.")


def _register():
    print_header("REGISTER A NEW ACCOUNT")
    print("Enter the four required items. Type /cancel to abort.")
    student_id = prompt_text("Student ID", validate=validator.validate_student_id, max_length=20)
    name = prompt_text("Name", validate=validator.validate_name, max_length=20)
    password = prompt_text("Password", validate=validator.validate_password, max_length=64)
    confirm = read_input("Confirm password: ")
    if confirm != password:
        print("Error: the two passwords do not match.")
        return
    tel = prompt_text("Contact (phone or e-mail)", validate=validator.validate_tel, max_length=30)
    ok, message = user_service.register_user(student_id, name, password, tel)
    print(message)


def _system_info():
    print_header("SYSTEM INFORMATION")
    summary = stats_service.get_summary()
    print(f"Database mode    : {db_mode_manager.current_mode}")
    print(f"Database file    : {db_manager.db_path}")
    print(f"Connection       : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"Log file         : {FILE_PATHS['log_dir']}/system.log")
    print(f"Backup directory : {FILE_PATHS['backup_dir']}")
    print(f"Chart directory  : {FILE_PATHS['charts_dir']}")
    print(f"Registered users : {summary['total_users']}")
    print(f"Books (titles)   : {summary['total_books']}")
    print(f"Copies in stock  : {summary['total_copies']}")
    print(f"Active loans     : {summary['active_loans']}")
    print(f"Reservations     : {summary['pending_reservations']}")
    print(f"Backups stored   : {len(backup_service.list_backups())}")
    pause()
