"""Top-level navigation: main menu, login and system information."""

from cli.admin_menu import admin_menu
from cli.circulation_menu import user_menu
from cli.common import ask, ask_password, choose, print_header, print_result, safe_action
from cli.help_menu import show_help
from cli.user_mgmt_menu import register_flow
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from utils.database import db_manager, describe_tables
from utils.validators import validate_password, validate_student_id

APP_VERSION = "1.0.0"


@safe_action
def login_flow():
    print_header("USER LOGIN")
    sid = ask("Student ID", validate_student_id)
    password = ask_password("Password", validate_password)
    ok, msg = auth_service.login(sid, password)
    print_result(ok, msg)
    if not ok:
        return
    try:
        if auth_service.is_admin():
            admin_menu()
        else:
            user_menu()
    finally:
        auth_service.logout()
        print("  You have logged out.")


@safe_action
def system_info():
    print_header("SYSTEM INFORMATION")
    print(f"  Version        : {APP_VERSION}")
    print(f"  Database mode  : {db_mode_manager.mode}")
    print(f"  Database file  : {db_manager.db_path}")
    status = "OK" if db_manager.test_connection() else "FAILED"
    print(f"  Connection     : {status}")
    print(describe_tables())
    print(f"  Log directory  : {FILE_PATHS['log_dir']}")
    print(f"  Backup folder  : {FILE_PATHS['backup_dir']}")
    print(f"  Chart folder   : {FILE_PATHS['chart_dir']}")


def run_app():
    """Main menu loop. Returns when the user exits."""
    options = [
        ("l", "User login"),
        ("r", "User registration"),
        ("i", "System information"),
        ("h", "Help information"),
    ]
    while True:
        idx = choose("MAIN MENU - Library Management System", options, back_label="Exit system")
        if idx is None:
            print("  Thank you for using the Library Management System. Goodbye!")
            return
        if idx == 0:
            login_flow()
        elif idx == 1:
            register_flow()
        elif idx == 2:
            system_info()
        else:
            show_help()
