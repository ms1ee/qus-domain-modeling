"""Top-level main menu: login, registration, system information, help and exit."""
import sys

from cli.common import ask_password, ask_valid, pause, print_result, print_title
from cli.forms import ask_new_password
from cli.help_info import show_help_menu
from cli.admin_menu import AdminMenu
from cli.menu import Menu, MenuOption
from cli.user_menu import UserMenu
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import db_manager
from utils.validators import validator


class MainMenu:
    """Entry screen shown at startup."""

    def __init__(self):
        self.menu = Menu(
            "LIBRARY MANAGEMENT SYSTEM - MAIN MENU",
            [
                MenuOption("User login", self.login, "l"),
                MenuOption("User registration", self.register, "r"),
                MenuOption("System information", self.system_info, "i"),
                MenuOption("Help information", show_help_menu, "h"),
                MenuOption("Exit system", lambda: None, "x", exit_menu=True),
            ],
            back_label=None,
        )

    def run(self) -> None:
        self.menu.run()

    def login(self) -> None:
        print_title("USER LOGIN")
        student_id = ask_valid("Student ID: ", validator.validate_student_id)
        password = ask_password("Password: ")
        ok, message = auth_service.login(student_id, password)
        print_result(ok, message)
        if not ok:
            pause()
            return
        try:
            if auth_service.current_user.is_admin_user:
                AdminMenu().run()
            else:
                UserMenu().run()
        finally:
            auth_service.logout()
        print("You have logged out.")

    def register(self) -> None:
        print_title("USER REGISTRATION")
        print("Enter your details. Type /back at any prompt to cancel.")
        student_id = ask_valid("Student ID (1-20 letters/digits): ", validator.validate_student_id)
        name = ask_valid("Name (1-20 characters): ", validator.validate_name)
        password = ask_new_password()
        tel = ask_valid("Contact phone/e-mail (optional, Enter to skip): ",
                        validator.validate_contact, optional=True)
        ok, message = user_service.register_user(student_id, name, password, tel or None)
        print_result(ok, message)
        pause()

    def system_info(self) -> None:
        print_title("SYSTEM INFORMATION")
        print(f"Python version      : {sys.version.split()[0]}")
        print(f"Database mode       : {db_mode_manager.current_mode or 'sqlite'}")
        print(f"Database file       : {db_manager.db_path}")
        status = "OK" if db_manager.test_connection() else "FAILED"
        print(f"Database connection : {status}")
        print(f"Registered users    : {user_service.count_users()}")
        print(f"Books in catalogue  : {book_service.count_books()}")
        print(f"Log directory       : {FILE_PATHS['log_dir']}")
        print(f"Backup directory    : {FILE_PATHS['backup_dir']}")
        pause()
