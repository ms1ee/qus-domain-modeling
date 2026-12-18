"""Main menu, login, registration and system information."""
import platform
import sys

from config.database_mode import db_mode_manager
from config.settings import APP_NAME, APP_VERSION, FILE_PATHS
from services.auth_service import auth_service
from services.user_service import user_service
from ui import help_text
from ui.admin_menu import admin_menu
from ui.console import (ExitRequested, ask, ask_confirm, pause, print_title,
                        run_action, run_menu)
from ui.forms import collect_registration, read_secret
from ui.user_menu import user_menu
from utils.database import db_manager
from utils.validators import validator


def login_flow():
    print_title("User Login")
    student_id = ask("Student ID: ")
    ok, error = validator.validate_student_id(student_id)
    if not ok:
        print(f"Error: {error}")
        pause()
        return
    password = read_secret("Password: ")
    ok, message = auth_service.login(student_id, password)
    print(message)
    if not ok:
        pause()
        return
    try:
        if auth_service.is_admin():
            admin_menu()
        else:
            user_menu()
    finally:
        auth_service.logout()
    print("You have been logged out.")
    pause()


def register_flow():
    print_title("User Registration")
    fields = collect_registration()
    if fields is None:
        print("Registration cancelled.")
        pause()
        return
    ok, message = user_service.register_user(*fields)
    print(message)
    pause()


def show_system_info():
    print_title("System Information")
    print(f"Application : {APP_NAME} v{APP_VERSION}")
    print(f"Python      : {sys.version.split()[0]} on {platform.system()}")
    print(f"DB mode     : {db_mode_manager.mode}")
    print(f"DB file     : {db_manager.db_path}")
    status = "OK" if db_manager.test_connection() else "UNAVAILABLE"
    print(f"DB status   : {status}")
    print(f"Log file    : {FILE_PATHS['log_file']}")
    print(f"Charts dir  : {FILE_PATHS['charts_dir']}")
    print(f"Backup dir  : {FILE_PATHS['backup_dir']}")
    print(f"Export dir  : {FILE_PATHS['export_dir']}")
    pause()


def show_help_menu():
    run_menu(
        "Help",
        [
            ("i", "Input format instructions", help_text.show_input_help),
            ("f", "Function descriptions", help_text.show_function_help),
            ("k", "Shortcut keys", help_text.show_shortcut_help),
        ],
        back_label="Back to main menu",
    )


def run_main_menu():
    while True:
        print_title(f"{APP_NAME} - Main Menu")
        print("  1. User login           [l]")
        print("  2. User registration    [r]")
        print("  3. System information   [s]")
        print("  4. Help                 [h]")
        print("  5. Exit system          [x]")
        choice = ask("Select an option: ").lower()
        if choice in ("1", "l"):
            run_action(login_flow)
        elif choice in ("2", "r"):
            run_action(register_flow)
        elif choice in ("3", "s"):
            run_action(show_system_info)
        elif choice in ("4", "h", "?"):
            run_action(show_help_menu)
        elif choice in ("5", "x", "q", "0"):
            if ask_confirm("Are you sure you want to exit the system?"):
                raise ExitRequested()
        else:
            print("Invalid option. Please try again.")
