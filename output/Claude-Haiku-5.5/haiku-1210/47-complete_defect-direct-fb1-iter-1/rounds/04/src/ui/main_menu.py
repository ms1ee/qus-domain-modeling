"""Main menu: login, registration, system information, help and exit."""
from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.user_service import user_service
from ui.admin_menu import AdminMenu
from ui.base_menu import ExitProgram, Menu, MenuItem
from ui.console import (
    ask,
    ask_password,
    print_error,
    print_info,
    print_result,
    print_section,
)
from ui.help_menu import HelpMenu
from ui.user_menu import UserMenu
from utils.database import TABLES, DatabaseError, db_manager
from utils.validators import validator


class MainMenu:
    """Entry point menu shown on program startup."""

    def __init__(self):
        self.menu = Menu("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", [
            MenuItem("User login", self.login, "l"),
            MenuItem("User registration", self.register, "r"),
            MenuItem("System information", self.system_info, "i"),
            MenuItem("Help", lambda: HelpMenu().run(), "h", submenu=True),
            MenuItem("Exit system", self.exit_system, "x", submenu=True),
        ], allow_back=False)

    def run(self):
        self.menu.run()

    def login(self):
        print_section("User login")
        student_id = ask("Student ID: ", check=validator.validate_student_id)
        password = ask_password("Password: ", check=validator.validate_password)
        ok, message = auth_service.login(student_id, password)
        print_result(ok, message)
        if not ok:
            return
        try:
            if auth_service.is_admin():
                AdminMenu().run()
            else:
                UserMenu().run()
        finally:
            auth_service.logout()
            print_info("You have been logged out.")

    def register(self):
        print_section("New user registration")
        student_id = ask("Student ID (letters and digits): ", check=validator.validate_student_id)
        name = ask("Name: ", check=validator.validate_name)
        password = ask_password("Password: ", check=validator.validate_password)
        if ask_password("Confirm password: ") != password:
            print_error("Passwords do not match. Registration cancelled.")
            return
        tel = ask("Contact (phone or email, optional): ", check=validator.validate_contact, allow_empty=True)
        ok, message = user_service.register_user(student_id, name, password, tel or None)
        print_result(ok, message)
        if ok:
            print_info("You can now log in from the main menu.")

    def system_info(self):
        print_section("System information")
        print(f"  Database mode   : {db_manager.mode}")
        print(f"  Database file   : {db_manager.db_path}")
        print(f"  Connection test : {'OK' if db_manager.test_connection() else 'FAILED'}")
        for table in TABLES:
            try:
                count = db_manager.execute_query(f"SELECT COUNT(*) AS cnt FROM {table}")[0]["cnt"]
            except DatabaseError:
                count = "unavailable"
            print_section(f"Table '{table}' ({count} row(s))")
            try:
                for column in db_manager.table_structure(table):
                    flags = " ".join(filter(None, [
                        "PRIMARY KEY" if column["pk"] else "",
                        "NOT NULL" if column["notnull"] else "",
                    ]))
                    print(f"  {column['name']:<14} {column['type']:<14} {flags}")
            except DatabaseError:
                print_error("Table structure is unavailable.")
        print_section("Locations and backups")
        print(f"  Logs          : {FILE_PATHS['log_dir']}")
        print(f"  Charts        : {FILE_PATHS['chart_dir']}")
        print(f"  Backups       : {FILE_PATHS['backup_dir']} ({len(backup_service.list_backups())} file(s))")
        status = "running" if backup_service.auto_backup_running() else "stopped"
        print(f"  Auto backup   : {status} (every {BACKUP_INTERVAL_SECONDS // 3600} hours)")

    def exit_system(self):
        raise ExitProgram()
