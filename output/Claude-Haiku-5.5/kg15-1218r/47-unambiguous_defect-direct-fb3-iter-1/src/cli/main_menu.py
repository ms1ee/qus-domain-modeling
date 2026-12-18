"""Main menu: login, registration, system information, help and exit."""

from cli.actions import register_flow
from cli.admin_menu import AdminMenu
from cli.console import ask, ask_password, pause, print_banner
from cli.help_menu import show_help_menu
from cli.menu import EXIT, Menu, MenuItem
from cli.user_menu import UserMenu
from config.database_mode import db_mode_manager
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.backup import backup_manager
from utils.database import db_manager
from utils.validators import validator
from config.settings import FILE_PATHS


def login_flow():
    print_banner("User Login")
    sid = ask("Student ID", validator.validate_student_id)
    if sid is None:
        return None
    password = ask_password("Password")
    if password is None:
        return None
    ok, msg = auth_service.login(sid, password)
    print(f"  {msg}")
    if not ok:
        pause()
        return None
    try:
        if auth_service.is_admin():
            result = AdminMenu().run()
        else:
            result = UserMenu(back_label="Logout").run()
    finally:
        auth_service.logout()
    return EXIT if result == EXIT else None


def system_info_flow():
    print_banner("System Information")
    connected = db_manager.test_connection()
    print("  Application     : Library Management System v1.0")
    print(f"  Database mode   : {db_mode_manager.current_mode or 'sqlite'}")
    print(f"  Database file   : {db_manager.db_path}")
    print(f"  Connection      : {'OK' if connected else 'FAILED'}")
    print(f"  Total books     : {book_service.count_books()}")
    print(f"  Total users     : {user_service.count_users()}")
    print(f"  Backups stored  : {len(backup_manager.list_backups())}")
    print(f"  Automatic backup: {'running' if backup_manager.is_running() else 'stopped'}")
    print(f"  Log file        : {FILE_PATHS['log_file']}")
    print(f"  Chart directory : {FILE_PATHS['charts_dir']}")
    pause()


class MainMenu:
    """Top-level menu shown at startup."""

    def __init__(self):
        self.menu = Menu(
            "Library Management System - Main Menu",
            [
                MenuItem("1", "l", "User login", login_flow),
                MenuItem("2", "r", "User registration", register_flow),
                MenuItem("3", "i", "System information", system_info_flow),
                MenuItem("4", "p", "Help information", show_help_menu),
            ],
            back_label="Exit system",
            help_func=show_help_menu,
        )

    def run(self):
        return self.menu.run()
