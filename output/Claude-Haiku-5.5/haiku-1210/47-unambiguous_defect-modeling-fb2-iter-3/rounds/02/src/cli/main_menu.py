"""Main entry menu: login, registration, system information, help and exit."""
from cli.admin_menu import run_admin_menu
from cli.common_actions import action_register
from cli.console import ask_password, confirm, pause, print_error, print_info, print_success, print_header
from cli.help_menu import show_help
from cli.menu import BACK, EXIT, Menu, MenuItem
from cli.user_menu import run_user_menu
from config.settings import FILE_PATHS
from config.database_mode import db_mode_manager
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import db_manager


def _login():
    print_header("User Login")
    student_id = ask("Student ID")
    if not student_id:
        print_error("Student ID cannot be empty.")
        pause()
        return None
    password = ask_password("Password")
    ok, msg = auth_service.login(student_id, password)
    if not ok:
        print_error(msg)
        pause()
        return None
    print_success(msg)
    if auth_service.current_user.is_admin:
        result = run_admin_menu()
    else:
        result = run_user_menu()
    auth_service.logout()
    print_info("You have been logged out.")
    return EXIT if result == EXIT else None


def _register():
    action_register()
    return None


def _system_info():
    print_header("System Information")
    print(f"  Database mode    : {db_mode_manager.current_mode or 'sqlite'}")
    print(f"  Database file    : {db_manager.db_path}")
    print(f"  Connection test  : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"  Registered users : {user_service.count_users()}")
    print(f"  Books in catalog : {book_service.count_books()}")
    print(f"  Log file         : {FILE_PATHS['log_file']}")
    print(f"  Backup directory : {FILE_PATHS['backup_dir']}")
    print(f"  Charts directory : {FILE_PATHS['charts_dir']}")
    print("  Version          : Library Management System 1.0")
    pause()
    return None


def _exit_system():
    if confirm("Exit the library management system?"):
        return EXIT
    return None


def run_main_menu():
    """Run the main menu. Returns EXIT when the program should stop."""
    menu = Menu(
        "Library Management System - Main Menu",
        [
            MenuItem("1", "User login", _login, "l"),
            MenuItem("2", "User registration", _register, "r"),
            MenuItem("3", "System information", _system_info, "i"),
            MenuItem("4", "Help information", show_help, "h"),
            MenuItem("5", "Exit system", _exit_system, "x"),
        ],
        help_callback=show_help,
    )
    result = menu.run()
    return EXIT if result in (EXIT, BACK) else result
