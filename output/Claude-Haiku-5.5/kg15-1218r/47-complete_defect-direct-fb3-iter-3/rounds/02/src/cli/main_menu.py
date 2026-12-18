"""Main menu: login, registration, system information, help and exit."""
from cli.admin_menu import run_admin_menu
from cli.common import ask_password, ask_valid, press_enter, print_details, print_section, print_title, run_menu, show_help
from cli.user_menu import run_user_menu
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.user_service import user_service
from utils.database import db_manager, describe_tables
from utils.validators import validator


def login_flow():
    print_title("USER LOGIN")
    from cli.common import read_password
    student_id = ask_valid("Student ID", validator.validate_student_id)
    password = read_password("Password: ")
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
        print("  You have been logged out.")


def register_flow():
    print_title("USER REGISTRATION")
    print("  Fill in the required fields. Type /cancel at any prompt to abort.")
    student_id = ask_valid("Student ID (letters and digits)", validator.validate_student_id)
    name = ask_valid("Name", validator.validate_name)
    password = ask_password("Password")
    tel = ask_valid("Contact phone/email (optional)", validator.validate_contact, optional=True)
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    print(f"  {'[OK] ' if ok else '[Failed] '}{message}")
    press_enter()


def show_system_info():
    print_title("SYSTEM INFORMATION")
    connected = db_manager.test_connection()
    print_details([
        ("Database mode", db_mode_manager.current_mode),
        ("Database file", db_manager.db_path),
        ("Connection", "OK" if connected else "FAILED"),
        ("Log file", FILE_PATHS["log_file"]),
        ("Charts folder", FILE_PATHS["charts_dir"]),
        ("Backup folder", FILE_PATHS["backup_dir"]),
    ])
    print_section("Table structure")
    print(describe_tables())
    press_enter()


def run_main_menu():
    items = [
        ("l", "User login", login_flow),
        ("r", "Register new user", register_flow),
        ("i", "System information", show_system_info),
        ("h", "Help information", show_help),
    ]
    run_menu("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", items, back_label="Exit system")
