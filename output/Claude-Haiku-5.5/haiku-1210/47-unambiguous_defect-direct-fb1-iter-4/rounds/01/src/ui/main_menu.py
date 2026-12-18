"""Top-level main menu: login, registration, system information, help and exit."""

from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.backup_service import backup_service
from ui.admin_menu import run_admin_menu
from ui.console import EXIT, BACK, Menu, MenuItem, ask, ask_secret, pause, print_heading
from ui.forms import collect_user_details
from ui.help import show_help_menu
from ui.user_menu import run_user_menu
from services.user_service import user_service
from utils.chart_generator import MATPLOTLIB_AVAILABLE
from utils.database import DatabaseError, db_manager


def _login_action():
    student_id = ask("Student ID")
    password = ask_secret("Password")
    success, message = auth_service.login(student_id, password)
    print(f"  {message}")
    if not success:
        pause()
        return None
    try:
        if auth_service.is_admin():
            return run_admin_menu()
        return run_user_menu()
    finally:
        auth_service.logout()


def _register_action():
    details = collect_user_details()
    success, message = user_service.register_user(
        details["student_id"], details["name"], details["password"], details["tel"])
    print(f"  {message}")
    pause()
    return None


def show_system_information():
    print_heading("SYSTEM INFORMATION")
    print(f"  Database mode : {db_mode_manager.current_mode.upper()}")
    print(f"  Database file : {db_manager.db_path}")
    status = "OK" if db_manager.test_connection() else "FAILED"
    print(f"  Connection    : {status}")
    for table in ("user", "book", "user_book"):
        try:
            columns = [c["name"] for c in db_manager.get_table_info(table)]
            print(f"  Table {table:<10}: {', '.join(columns) if columns else 'NOT FOUND'}")
        except DatabaseError:
            print(f"  Table {table:<10}: unavailable (see logs)")
    print(f"  Log file      : {FILE_PATHS['log_file']}")
    print(f"  Backup folder : {FILE_PATHS['backup_dir']} ({len(backup_service.list_backups())} backup(s))")
    print(f"  Charts folder : {FILE_PATHS['charts_dir']}")
    print(f"  Matplotlib    : {'available' if MATPLOTLIB_AVAILABLE else 'NOT installed'}")
    print(f"  Auto-backup   : {'running' if backup_service.is_auto_backup_running() else 'stopped'}")
    current = auth_service.current_user["Name"] if auth_service.current_user else "nobody"
    print(f"  Logged in as  : {current}")
    pause()
    return None


def run_main_menu():
    """Show the main menu until the user exits. Returns when the program should end."""
    menu = Menu("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", [
        MenuItem("Login", _login_action, "l"),
        MenuItem("Register new account", _register_action, "r"),
        MenuItem("System information", show_system_information, "i"),
        MenuItem("Help", show_help_menu, "h"),
        MenuItem("Exit system", lambda: EXIT, "x"),
    ], back_label="Exit system")
    return menu.run()
