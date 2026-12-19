"""Main menu: login, registration, system information, help and exit."""
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.user_service import user_service
from ui.admin_menu import AdminMenu
from ui.console import EXIT, Menu, MenuItem, ask, ask_password, pause, report
from ui.help import HELP_MAIN, show_help_menu
from ui.user_menu import UserFunctionsMenu
from utils.database import DatabaseError, db_manager
from utils.validators import validator

TABLES = ("user", "book", "user_book")


def print_database_report():
    """Report the database mode, connection status and table structures."""
    print("\n[Database status]")
    print(f"  Mode         : {db_mode_manager.mode or 'not selected'}")
    print(f"  Database file: {db_manager.db_path}")
    connected = db_manager.test_connection()
    status = "OK - connected successfully" if connected else "FAILED - check database settings"
    print(f"  Connection   : {status}")
    if not connected:
        return
    for table in TABLES:
        print(f"  Table '{table}':")
        try:
            columns = db_manager.get_table_structure(table)
        except DatabaseError as exc:
            print(f"    ! Cannot read table structure: {exc}")
            continue
        for col in columns:
            flags = []
            if col["pk"]:
                flags.append("PRIMARY KEY")
            if col["notnull"]:
                flags.append("NOT NULL")
            print(f"    - {col['name']:<14} {(col['type'] or 'TEXT'):<16} {' '.join(flags)}")


def show_system_info():
    print_database_report()
    print("\n[Directories]")
    for key in ("data_dir", "backup_dir", "chart_dir", "log_dir"):
        print(f"  {key:<12}: {FILE_PATHS[key]}")
    pause()
    return None


def login_flow():
    sid = ask("Student ID", validator.validate_student_id)
    if sid is None:
        return None
    password = ask_password("Password")
    if password is None:
        return None
    ok, message = auth_service.login(sid, password)
    print("  " + message)
    if not ok:
        pause()
        return None
    try:
        if auth_service.current_user.is_administrator:
            result = AdminMenu().run()
        else:
            result = UserFunctionsMenu(auth_service.current_user).run()
    finally:
        auth_service.logout()
    print("  Logged out.")
    return result


def register_flow():
    sid = ask("New student ID", validator.validate_student_id)
    if sid is None:
        return None
    name = ask("Name", validator.validate_name)
    if name is None:
        return None
    password = ask_password("Password (6-40 characters)", validator.validate_password)
    if password is None:
        return None
    confirm_password = ask_password("Confirm password")
    if confirm_password is None:
        return None
    if confirm_password != password:
        print("  ! Passwords do not match. Registration cancelled.")
        pause()
        return None
    tel = ask("Contact (phone or email, optional)", validator.validate_tel, optional=True)
    if tel is None:
        return None
    report(user_service.register_user(sid, name, password, tel or None))
    pause()
    return None


class MainMenu:
    """The main menu shown at startup."""

    def __init__(self):
        self.menu = Menu("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", [
            MenuItem("1", "l", "User login", login_flow),
            MenuItem("2", "r", "Register a new account", register_flow),
            MenuItem("3", "i", "System information", show_system_info),
            MenuItem("4", "h", "Help", show_help_menu),
            MenuItem("0", "q", "Exit system", lambda: EXIT),
        ], back_label=None, help_text=HELP_MAIN)

    def run(self):
        return self.menu.run()
