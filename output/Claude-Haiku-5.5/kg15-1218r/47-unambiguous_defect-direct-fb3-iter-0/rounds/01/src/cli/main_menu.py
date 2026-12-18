"""Level-1 main menu: login, registration, system information and exit."""
from config.settings import APP_NAME, APP_VERSION, DB_POOL_SIZE, FILE_PATHS
from cli.admin_menu import AdminMenu
from cli.console import (
    ExitRequested,
    print_header,
    pause,
    read_login_password,
    read_password,
    read_valid,
    report,
)
from cli.menu import Menu
from cli.user_menu import UserMenu
from services.auth_service import auth_service
from services.user_service import user_service
from utils.database import db_manager
from utils.logger import log_system_event
from utils.validators import validator


class MainMenu:
    def __init__(self):
        self.menu = Menu(f"{APP_NAME.upper()} - MAIN MENU", [
            ("l", "User login", self.login),
            ("r", "User registration", self.register),
            ("i", "System information", self.system_info),
            ("x", "Exit system", self.exit_system),
        ])

    def run(self):
        self.menu.run()

    def login(self):
        print_header("USER LOGIN")
        student_id = read_valid("Student ID", validator.validate_student_id)
        if student_id is None:
            return
        password = read_login_password()
        if password is None:
            return
        ok, message = auth_service.login(student_id, password)
        report(ok, message)
        if not ok:
            pause()
            return
        log_system_event("SESSION", f"login {student_id}")
        try:
            if auth_service.is_admin():
                AdminMenu().run()
            else:
                UserMenu().run()
        finally:
            auth_service.logout()
        print("  You have logged out.")

    def register(self):
        print_header("USER REGISTRATION")
        student_id = read_valid("Student ID (4-20 letters/digits)", validator.validate_student_id)
        if student_id is None:
            return
        name = read_valid("Name", validator.validate_name)
        if name is None:
            return
        password = read_password("Password (6-20 characters)")
        if password is None:
            return
        contact = read_valid("Contact (phone or e-mail, Enter to skip)", validator.validate_tel)
        if contact is None:
            return
        ok, message = user_service.register_user(student_id, name, password, contact or None)
        report(ok, message)
        pause()

    def system_info(self):
        print_header("SYSTEM INFORMATION")
        print(f"  Application  : {APP_NAME} v{APP_VERSION}")
        print(f"  Database     : SQLite ({db_manager.db_path})")
        print(f"  Connection   : {'OK' if db_manager.test_connection() else 'FAILED'}")
        print(f"  Pool size    : {DB_POOL_SIZE}")
        print(f"  Log file     : {FILE_PATHS['log_file']}")
        print(f"  Chart folder : {FILE_PATHS['chart_dir']}")
        print(f"  Backup folder: {FILE_PATHS['backup_dir']}")
        pause()

    def exit_system(self):
        raise ExitRequested()
