"""Top-level menu: login, registration, system information, help and exit."""
from config.settings import APP_NAME, FILE_PATHS
from services.auth_service import auth_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui.admin_menu import build_admin_menu
from ui.console import Menu, ask, ask_secret, confirm, pause, prompt
from ui.help_menu import show_help
from ui.user_menu import build_user_menu
from utils.database import db_manager
from utils.validators import validator


def do_login():
    student_id = ask("Student ID", validator.validate_student_id)
    if student_id is None:
        return None
    password = ask_secret("Password")
    if password is None:
        return None
    ok, message = auth_service.login(student_id, password)
    print(f"  {message}")
    if not ok:
        pause()
        return None
    user = auth_service.current_user
    menu = build_admin_menu() if user.is_admin else build_user_menu(as_regular=True)
    menu.run()
    auth_service.logout()
    print("  You have been logged out.")
    return None


def do_register():
    print("\n----- User registration -----")
    student_id = ask("Student ID (letters/digits, max 20)", validator.validate_student_id)
    if student_id is None:
        return None
    name = ask("Name (1-20 characters)", validator.validate_name)
    if name is None:
        return None
    password = ask_secret("Password")
    if password is None:
        return None
    ok, error = validator.validate_password(password)
    if not ok:
        print(f"  Invalid input: {error}")
        pause()
        return None
    confirm_password = ask_secret("Confirm password")
    if confirm_password is None:
        return None
    if confirm_password != password:
        print("  Passwords do not match. Registration cancelled.")
        pause()
        return None
    tel = ask("Contact (phone or e-mail, Enter to skip)", validator.validate_tel)
    if tel is None:
        return None
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    print(f"  {message}")
    pause()
    return None


def show_system_info():
    print(f"\n===== {APP_NAME} - System information =====")
    print("  Database mode : SQLite")
    print(f"  Database file : {db_manager.db_path}")
    print(f"  Connection    : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"  Log file      : {FILE_PATHS['log_dir']}/system.log")
    print(f"  Charts folder : {FILE_PATHS['charts_dir']}")
    print(f"  Backup folder : {FILE_PATHS['backup_dir']}")
    summary = stats_service.get_summary()
    print(f"  Total books   : {summary['total_books']}")
    print(f"  Total users   : {summary['total_users']}")
    print(f"  Active loans  : {summary['active_loans']}")
    print(f"  Reservations  : {summary['reservations']}")
    pause()
    return None


def do_exit():
    if confirm("Are you sure you want to exit the system?"):
        return "exit"
    return None


def build_main_menu():
    menu = Menu(f"{APP_NAME} - Main Menu")
    menu.add("1", "l", "User login", do_login)
    menu.add("2", "r", "User registration", do_register)
    menu.add("3", "i", "System information", show_system_info)
    menu.add("4", "h", "Help", show_help)
    menu.add("0", "q", "Exit system", do_exit)
    return menu
