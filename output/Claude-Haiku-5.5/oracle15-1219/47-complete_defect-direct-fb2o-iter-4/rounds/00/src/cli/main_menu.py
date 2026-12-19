"""Main menu: login, registration, system information, help and exit."""
from cli.admin_menu import AdminMenu
from cli.help import show_help_index
from cli.io_utils import ExitRequested, Menu, MenuItem, ask, ask_secret
from cli.user_menu import UserMenu
from config.settings import BORROW_LIMIT, FILE_PATHS, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from services.user_service import user_service
from utils.backup import backup_manager
from utils.database import DatabaseError, db_manager
from utils.validators import validator


class MainMenu:
    def __init__(self):
        self.menu = Menu(
            "Library Management System - Main Menu",
            [
                MenuItem("1", "User login", self.login, "l"),
                MenuItem("2", "User registration", self.register, "n"),
                MenuItem("3", "System information", self.system_info, "i"),
                MenuItem("4", "Help information", show_help_index, None),
                MenuItem("5", "Exit system", self.exit_system, "x"),
            ],
            allow_back=False,
        )

    def run(self):
        self.menu.run()

    def login(self):
        sid = ask("Student ID", validator.validate_student_id)
        password = ask_secret("Password", validator.validate_password)
        ok, message = auth_service.login(sid, password)
        print(("[OK] " if ok else "[ERROR] ") + message)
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

    def register(self):
        sid = ask("Student ID", validator.validate_student_id)
        name = ask("Name", validator.validate_name)
        tel = ask("Contact (phone or e-mail, optional)", validator.validate_contact, optional=True)
        password = ask_secret("Password", validator.validate_password)
        confirm_password = ask_secret("Confirm password")
        if password != confirm_password:
            print("[ERROR] Passwords do not match.")
            return
        ok, message = user_service.register_user(sid, name, password, tel or None)
        print(("[OK] " if ok else "[ERROR] ") + message)

    def system_info(self):
        print("\n--- System information ---")
        print("Database mode   : SQLite")
        print(f"Database file   : {db_manager.db_path}")
        status = "connected" if db_manager.test_connection() else "NOT reachable"
        print(f"Connection      : {status}")
        for table in ("user", "book", "user_book"):
            try:
                count = db_manager.execute_query(f"SELECT COUNT(*) AS value FROM {table}")[0]["value"]
            except DatabaseError:
                count = "unavailable"
            print(f"Table {table:<10}: {count} record(s)")
        print(f"Borrow limit    : {BORROW_LIMIT} books per user")
        print(f"Loan period     : {LOAN_PERIOD_DAYS} days")
        print(f"Backups stored  : {len(backup_manager.list_backups())}")
        print(f"Log file        : {FILE_PATHS['log_file']}")
        print(f"Charts directory: {FILE_PATHS['charts_dir']}")

    def exit_system(self):
        raise ExitRequested()
