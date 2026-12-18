"""Main menu: login, registration, system information, help and exit."""
from config import database as database_config
from config import settings
from config.database_mode import db_mode_manager
from services.auth_service import auth_service
from services.stats_service import stats_service
from ui.admin_menu import AdminMenu
from ui.console import EXIT_APP, Menu, MenuItem, ask_validated, print_banner, print_message, wait_for_enter
from ui.help_screen import show_help
from ui.user_menu import UserMenu, register_user_interactive
from utils.database import db_manager
from utils.validators import validator


class MainMenu:
    def __init__(self):
        self.menu = Menu(
            "LIBRARY MANAGEMENT SYSTEM - MAIN MENU",
            [
                MenuItem("User login", self._login, "l"),
                MenuItem("User registration", register_user_interactive, "r"),
                MenuItem("System information", self._system_info, "i"),
                MenuItem("Help", show_help, "h"),
                MenuItem("Exit system", lambda: EXIT_APP, "x"),
            ],
            allow_back=False,
        )

    def run(self):
        self.menu.run()

    def _login(self):
        sid = ask_validated("Student ID", validator.validate_student_id)
        if sid is None:
            return None
        password = ask_validated("Password", validator.validate_password)
        if password is None:
            return None
        ok, msg = auth_service.login(sid, password)
        print_message(ok, msg)
        if not ok:
            wait_for_enter()
            return None
        try:
            menu = AdminMenu() if auth_service.is_admin() else UserMenu()
            result = menu.run()
        finally:
            auth_service.logout()
        print("You have been logged out.")
        return EXIT_APP if result == EXIT_APP else None

    def _system_info(self):
        print_banner("SYSTEM INFORMATION")
        print(f"Database mode : {db_mode_manager.mode or database_config.DATABASE_MODE}")
        print(f"Database file : {db_manager.db_path}")
        print(f"Connection    : {'OK' if db_manager.test_connection() else 'FAILED'}")
        print(f"Log file      : {settings.FILE_PATHS['log_file']}")
        print(f"Charts folder : {settings.FILE_PATHS['charts_dir']}")
        print(f"Backup folder : {settings.FILE_PATHS['backup_dir']}")
        overview = stats_service.get_overview()
        if overview:
            print(f"Book titles   : {overview['total_titles']}")
            print(f"Total copies  : {overview['total_copies']}")
            print(f"Users         : {overview['total_users']}")
            print(f"Active loans  : {overview['active_loans']}")
        wait_for_enter()
        return None
