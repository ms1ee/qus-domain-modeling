"""Main menu: login, registration, system information and help."""
from config.database_mode import db_mode_manager
from config.settings import APP_NAME, BACKUP_DIR, CHARTS_DIR, LOG_FILE
from services.auth_service import auth_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui.admin_menu import run_admin_menu
from ui.console import ask, ask_validated, print_header, run_menu, show_result
from ui.help_text import show_help
from ui.user_menu import run_user_menu
from utils.database import db_manager
from utils.validators import validator


def _login():
    print_header("User Login")
    student_id = ask_validated("Student ID", validator.validate_student_id)
    if student_id is None:
        return
    password = ask_validated("Password", validator.validate_password, allow_cancel=False)
    ok, msg = auth_service.login(student_id, password)
    show_result(ok, msg)
    if not ok:
        return
    if auth_service.is_admin():
        run_admin_menu()
    else:
        run_user_menu()
    print("  You have been logged out.")


def _register():
    print_header("User Registration")
    student_id = ask_validated("Student ID (letters/digits, 1-20)", validator.validate_student_id)
    if student_id is None:
        return
    name = ask_validated("Name", validator.validate_name)
    if name is None:
        return
    password = ask_validated("Password (6-32 characters)", validator.validate_password)
    if password is None:
        return
    if ask("Confirm password: ") != password:
        print("  [ERROR] Passwords do not match.")
        return
    tel = ask_validated("Contact phone or e-mail (optional)", validator.validate_tel, required=False)
    if tel is None:
        return
    ok, msg = user_service.register_user(student_id, name, password, tel or None)
    show_result(ok, msg)


def _system_info():
    print_header("System Information")
    print(f"  Application      : {APP_NAME}")
    print(f"  Database mode    : {db_mode_manager.get_mode()}")
    print(f"  Database file    : {db_manager.db_path}")
    print(f"  Connection       : {'OK' if db_manager.test_connection() else 'FAILED'}")
    overview = stats_service.get_overview()
    print(f"  Books / users    : {overview['total_books']} / {overview['total_users']}")
    print(f"  Active loans     : {overview['active_loans']}")
    print(f"  Reservations     : {overview['active_reservations']}")
    print(f"  Backup directory : {BACKUP_DIR}")
    print(f"  Chart directory  : {CHARTS_DIR}")
    print(f"  Log file         : {LOG_FILE}")


def run_main_menu() -> None:
    options = [
        ("1", "l", "User login", _login),
        ("2", "r", "User registration", _register),
        ("3", "i", "System information", _system_info),
        ("4", "h", "Help information", show_help),
    ]
    run_menu(APP_NAME, options, exit_label="Exit system")
