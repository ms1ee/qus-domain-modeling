"""Top-level main menu: login, registration, system information, help and exit."""
import platform

from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.user_service import user_service
from ui.admin_menu import run_admin_menu
from ui.console import ask, choose, confirm, press_enter, print_banner, read_password, run_action
from ui.help_menu import run_help_menu
from ui.user_admin_menu import register_new_user_flow
from ui.user_menu import run_user_menu
from utils.database import db_manager
from utils.validators import validator


def _login_flow():
    sid = ask("Student ID", validator.validate_student_id)
    if sid is None:
        return
    password = read_password("Password")
    ok, msg = auth_service.login(sid, password)
    print(f"  {msg}")
    if not ok:
        return
    try:
        if auth_service.is_admin():
            run_admin_menu()
        else:
            run_user_menu()
    finally:
        auth_service.logout()


def _system_info():
    print_banner("SYSTEM INFORMATION")
    print(f"  Python version   : {platform.python_version()}")
    print(f"  Database mode    : {db_mode_manager.mode}")
    print(f"  Database file    : {db_manager.db_path}")
    print(f"  Connection       : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"  Registered users : {len(user_service.get_all_users())}")
    print(f"  Books in catalog : {len(book_service.get_all_books())}")
    print(f"  Backup files     : {len(backup_service.list_backups())} (in {FILE_PATHS['backup_dir']})")
    print(f"  Charts directory : {FILE_PATHS['chart_dir']}")
    print(f"  Operation log    : {FILE_PATHS['operation_log']}")
    print(f"  System log       : {FILE_PATHS['system_log']}")
    press_enter()


def run_main_menu():
    while True:
        choice = choose("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", [
            ("1", "l", "User login"),
            ("2", "r", "Register new account"),
            ("3", "i", "System information"),
            ("4", "h", "Help"),
            ("0", "q", "Exit system"),
        ])
        if choice == "1":
            run_action(_login_flow)
        elif choice == "2":
            run_action(register_new_user_flow)
        elif choice == "3":
            run_action(_system_info)
        elif choice == "4":
            run_action(run_help_menu)
        elif choice == "0":
            if confirm("Are you sure you want to exit the system?"):
                return
