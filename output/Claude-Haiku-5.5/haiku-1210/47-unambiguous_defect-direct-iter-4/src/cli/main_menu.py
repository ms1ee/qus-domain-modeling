"""Startup main menu: login, registration, system information and help."""
from config import settings
from config.database_mode import db_mode_manager
from cli import admin_menu, user_menu
from cli.help import show_help_menu
from cli.io_utils import ask, ask_new_password, prompt
from cli.menu import Menu, MenuItem
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import db_manager
from utils.validators import validator


def login_flow():
    sid = ask("Student ID", validator.validate_student_id)
    password = prompt("Password: ")
    ok, message = auth_service.login(sid, password)
    print(message)
    if not ok:
        return
    try:
        if auth_service.is_admin():
            admin_menu.run_admin_menu()
        else:
            user_menu.run_user_menu()
    finally:
        auth_service.logout()
        print("You have logged out.")


def register_flow():
    print("Create a new account. Type 'cancel' at any prompt to abort.")
    sid = ask("Student ID (3-20 letters/digits)", validator.validate_student_id)
    name = ask("Name", validator.validate_name)
    password = ask_new_password()
    tel = ask("Contact phone or e-mail (optional)", validator.validate_contact, optional=True)
    ok, message = user_service.register_user(sid, name, password, tel or None)
    print(message)


def show_system_info():
    connected = db_manager.test_connection()
    print()
    print(f"{settings.APP_NAME} v{settings.APP_VERSION}")
    print(f"  Database mode    : {db_mode_manager.mode or 'not selected'}")
    print(f"  Database file    : {db_manager.db_path}")
    print(f"  Connection       : {'OK' if connected else 'FAILED'}")
    print(f"  Registered users : {user_service.count_users()}")
    print(f"  Books in catalog : {book_service.count_books()}")
    print(f"  Log directory    : {settings.FILE_PATHS['log_dir']}")
    print(f"  Charts directory : {settings.FILE_PATHS['charts_dir']}")
    print(f"  Backup directory : {settings.FILE_PATHS['backup_dir']}")


def run_main_menu():
    items = [
        MenuItem("l", "Log in", login_flow),
        MenuItem("r", "Register a new account", register_flow),
        MenuItem("i", "System information", show_system_info),
        MenuItem("h", "Help", show_help_menu),
    ]
    Menu("Main Menu - Library Management System", items, back_label="Exit system").run()
