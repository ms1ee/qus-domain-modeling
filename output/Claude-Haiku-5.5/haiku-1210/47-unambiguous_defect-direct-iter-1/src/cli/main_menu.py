"""Main menu shown at program startup."""
from cli.admin_menu import AdminMenu
from cli.console import Menu, SessionExit, pause, print_header, prompt_valid, read_password
from cli.help_menu import HelpMenu
from cli.user_menu import UserMenu
from cli.user_mgmt_menu import register_new_user
from config.database_mode import db_mode_manager
from config.settings import APP_NAME, APP_VERSION, FILE_PATHS
from services.auth_service import auth_service
from utils.database import db_manager, describe_tables
from utils.validators import validator

MAIN_HELP = """
  Choose an option by number or by the shortcut letter in brackets.
  Login and registration are required before using borrowing features.
  Type /cancel at any prompt to abort the current operation.
  Use 0 in a submenu to go back; use 0 or Q here to exit the system.
"""


class MainMenu:
    def __init__(self):
        self.menu = Menu(
            f"{APP_NAME} v{APP_VERSION} - Main Menu",
            [
                ("User login", self.login, "L"),
                ("User registration", self.register, "R"),
                ("System information", self.system_info, "I"),
                ("Help information", HelpMenu().run, "H"),
                ("Exit system", self.exit_system, "Q"),
            ],
            root=True,
            help_text=MAIN_HELP,
        )

    def run(self):
        self.menu.run()

    @staticmethod
    def exit_system():
        raise SessionExit()

    def login(self):
        print_header("User Login")
        student_id = prompt_valid("Student ID: ", validator.validate_student_id)
        password = read_password("Password: ")
        ok, message = auth_service.login(student_id, password)
        print(f"  {message}")
        if not ok:
            pause()
            return
        try:
            if auth_service.is_admin():
                AdminMenu().run()
            else:
                UserMenu().run()
        finally:
            auth_service.logout()
            print("  You have been logged out.")

    def register(self):
        print_header("User Registration")
        print("  Provide your details. Type /cancel at any prompt to abort.")
        ok, message = register_new_user()
        print(f"  {message}")
        pause()

    def system_info(self):
        print_header("System Information")
        print(f"  Application    : {APP_NAME} v{APP_VERSION}")
        print(f"  Database mode  : {db_mode_manager.current_mode}")
        print(f"  Database file  : {db_manager.db_path}")
        connected = db_manager.test_connection()
        print(f"  Connection     : {'CONNECTED' if connected else 'FAILED'}")
        print("  Table structure:")
        print(describe_tables())
        print(f"  Log file       : {FILE_PATHS['log_file']}")
        print(f"  Charts folder  : {FILE_PATHS['charts_dir']}")
        print(f"  Backup folder  : {FILE_PATHS['backup_dir']}")
        pause()
