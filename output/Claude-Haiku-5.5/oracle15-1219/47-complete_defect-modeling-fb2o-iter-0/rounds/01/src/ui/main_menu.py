"""Main menu: login, registration, system information, help and exit."""
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from ui.admin_menu import run_admin_menu
from ui.console import ask_field, ask_secret, print_error, print_header, print_info, print_success
from ui.help_info import show_function_help, show_input_format_help, show_shortcut_help
from ui.menu import Menu
from ui.user_menu import register_user_flow, run_user_menu
from utils.database import db_manager
from utils.validators import validator


def login_flow():
    sid = ask_field("Student ID", validator.validate_student_id)
    password = ask_secret("Password")
    if not password:
        print_error("Password cannot be empty.")
        return None
    ok, message = auth_service.login(sid, password)
    if not ok:
        print_error(message)
        return None
    print_success(message)
    try:
        if auth_service.is_admin:
            run_admin_menu()
        else:
            run_user_menu(back_label="Logout")
    finally:
        auth_service.logout()
        print_info("You have logged out.")
    return None


def system_info_flow():
    print_header("System Information")
    print("  Library Management System v1.0")
    print(f"  Database mode : SQLite")
    print(f"  Database file : {db_manager.db_path}")
    print(f"  Connection    : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"  Active mode   : {db_mode_manager.current_mode}")
    print(f"  Registered users : {user_service.count_users()}")
    print(f"  Book titles      : {book_service.count_books()}")
    print(f"  Log file      : {FILE_PATHS['log_file']}")
    print(f"  Chart folder  : {FILE_PATHS['charts_dir']}")
    print(f"  Backup folder : {FILE_PATHS['backup_dir']}")
    print("  Roles         : Regular User (borrow, return, reserve, query)")
    print("                  Administrator (all functions)")
    return None


def run_help_menu():
    menu = Menu("Help Information", back_label="Back to main menu")
    menu.add_item("Input format instructions", lambda: show_input_format_help(), "f")
    menu.add_item("Function descriptions", lambda: show_function_help(), "n")
    menu.add_item("Shortcut key prompts", lambda: show_shortcut_help(), "k")
    menu.run()
    return None


def run_main_menu():
    menu = Menu("Library Management System - Main Menu", back_label="Exit system")
    menu.add_item("User login", login_flow, "l")
    menu.add_item("User registration", register_user_flow, "r")
    menu.add_item("System information", system_info_flow, "i")
    menu.add_item("Help information", run_help_menu, "g")
    menu.add_item("Exit system", lambda: "EXIT", "q")
    menu.run()
