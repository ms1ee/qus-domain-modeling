"""Application bootstrap and top-level menus: login, registration, system information."""
import getpass

from config.database_mode import db_mode_manager
from config.settings import (BACKUP_INTERVAL_HOURS, BORROW_LIMITS, FILE_PATHS,
                             LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD, ensure_directories)
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.user_service import user_service
from utils.database import db_manager, init_database
from utils.logger import log_system_event
from cli.admin_menus import admin_menu
from cli.console import MenuItem, ask, print_result, print_title, run_menu
from cli.help_views import help_menu
from cli.user_menus import register_flow, user_menu


def startup():
    """Prepare directories, select the database, initialise tables and start backups."""
    ensure_directories()
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    init_database()
    if user_service.ensure_default_admin():
        print("[INFO] A default administrator was created: ID 'admin', password 'admin123'.")
        print("[INFO] Change this password via Admin menu > User management > Update user.")
    backup_service.start_periodic_backup(BACKUP_INTERVAL_HOURS)
    log_system_event("STARTUP", f"mode={db_mode_manager.mode}")


def login_flow():
    print_title("User login")
    student_id = ask("Student ID")
    password = getpass.getpass("Password (hidden): ")
    ok, message = auth_service.login(student_id, password)
    print_result(ok, message)
    if not ok:
        return None
    if auth_service.is_admin():
        admin_menu(top_level=True)
    else:
        user_menu(top_level=True)
    auth_service.logout()
    print("  You have logged out.")
    return None


def system_info():
    print_title("System information")
    connected = db_manager.test_connection()
    print(f"  Database mode      : {db_mode_manager.mode}")
    print(f"  Database file      : {db_manager.db_path}")
    print(f"  Connection status  : {'OK' if connected else 'FAILED'}")
    print(f"  Log file           : {FILE_PATHS['log_file']}")
    print(f"  Charts directory   : {FILE_PATHS['charts_dir']}")
    print(f"  Backup directory   : {FILE_PATHS['backup_dir']}")
    print(f"  Backups available  : {len(backup_service.list_backups())}")
    print(f"  Borrow limits      : regular users {BORROW_LIMITS['user']}, administrators {BORROW_LIMITS['admin']}")
    print(f"  Loan period        : {LOAN_PERIOD_DAYS} days")
    print(f"  Low-stock threshold: {LOW_STOCK_THRESHOLD}")
    print(f"  Automatic backup   : every {BACKUP_INTERVAL_HOURS} hours")


def run_app():
    """Start the program and show the main menu until the user exits."""
    startup()
    run_menu(
        "Library Management System",
        [
            MenuItem("1", "User login", login_flow, "l"),
            MenuItem("2", "New user registration", register_flow, "r"),
            MenuItem("3", "System information", system_info, "s"),
            MenuItem("4", "Help", help_menu, "h"),
        ],
        back_label="Exit system",
        help_action=help_menu,
    )
    print("Goodbye!")
    backup_service.stop_periodic_backup()
    db_manager.close_all()
