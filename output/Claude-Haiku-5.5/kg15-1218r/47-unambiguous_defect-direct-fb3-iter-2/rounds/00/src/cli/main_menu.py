"""Main menu: login, registration, system information and help."""
from cli.admin_menu import AdminMenu
from cli.help_info import show_help_menu
from cli.menu_helpers import (Menu, print_banner, prompt_new_password, prompt_valid, read_password)
from cli.user_menu import UserMenu
from config import settings
from config.database_mode import db_mode_manager
from services.auth_service import auth_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import db_manager
from utils.validators import validator


def login_flow():
    print_banner("User Login")
    sid = prompt_valid("Student ID", validator.validate_student_id)
    if sid is None:
        print("Login cancelled.")
        return
    password = read_password("Password (hidden): ")
    if password is None:
        print("Login cancelled.")
        return
    ok, msg = auth_service.login(sid, password)
    print(msg)
    if not ok:
        return
    try:
        if auth_service.is_admin():
            AdminMenu().run()
        else:
            UserMenu().run()
    finally:
        auth_service.logout()
        print("You have been logged out.")


def register_flow():
    print_banner("New User Registration")
    sid = prompt_valid("Student ID (4-10 letters or digits)", validator.validate_student_id)
    if sid is None:
        return
    name = prompt_valid("Name", validator.validate_name)
    if name is None:
        return
    password = prompt_new_password()
    if password is None:
        return
    tel = prompt_valid("Contact (phone or e-mail, optional)", validator.validate_contact, allow_empty=True)
    if tel is None:
        return
    _ok, msg = user_service.register_user(sid, name, password, tel or None)
    print(msg)


def show_system_info():
    summary = stats_service.get_summary()
    print_banner("System Information")
    print(f"Application root : {settings.PROJECT_ROOT}")
    print(f"Database mode    : {db_mode_manager.mode}")
    print(f"Database file    : {db_manager.db_path}")
    status = "connected" if db_manager.test_connection() else "NOT reachable"
    print(f"Connection status: {status}")
    print("Tables           : user, book, user_book, circulation_history")
    print(f"Total users      : {summary['total_users']}")
    print(f"Total books      : {summary['total_books']}")
    print(f"Active loans     : {summary['active_loans']}")
    print(f"Log file         : {settings.FILE_PATHS['log_file']}")
    print(f"Backup directory : {settings.FILE_PATHS['backup_dir']}")
    print(f"Chart directory  : {settings.FILE_PATHS['charts_dir']}")


def build_main_menu():
    return Menu(
        "Library Management System - Main Menu",
        [
            ("User login", "l", login_flow),
            ("User registration", "r", register_flow),
            ("System information", "i", show_system_info),
            ("Help information", "h", show_help_menu),
        ],
        back_label="Exit system",
        back_shortcut="x",
    )
