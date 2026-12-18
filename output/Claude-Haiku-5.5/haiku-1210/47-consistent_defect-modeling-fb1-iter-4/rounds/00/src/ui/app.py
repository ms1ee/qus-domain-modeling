"""Application shell: startup report, main menu, login and registration flows, system information."""

from config.database_mode import db_mode_manager
from config.settings import (DEFAULT_ADMIN_ID, FILE_PATHS, LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN,
                             MAX_BORROW_REGULAR, MAX_COPIES_PER_USER_PER_BOOK)
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui.admin_menu import show_admin_menu
from ui.console import (Menu, MenuItem, ask, ask_password, pause, print_section, print_title,
                        print_result)
from ui.help import show_help_menu
from ui.user_menu import show_user_menu
from utils.database import db_manager
from utils.logger import log_system_event
from utils.validators import validator

APP_VERSION = "1.0.0"


def print_banner():
    print_title(f"LIBRARY MANAGEMENT SYSTEM  v{APP_VERSION}")


def report_database_status():
    """Report connection status and the table structures at startup."""
    print_section("Database initialisation")
    print(f"  Database mode : {db_mode_manager.current_mode}")
    print(f"  Database file : {db_manager.db_path}")
    connected = db_manager.test_connection()
    print(f"  Connection    : {'OK' if connected else 'FAILED - check the database path and permissions'}")
    if not connected:
        return False
    for table in ("user", "book", "user_book"):
        try:
            columns = db_manager.execute_query(f"PRAGMA table_info({table})")
        except Exception as exc:  # noqa: BLE001 - report and continue
            print(f"  Table '{table}': cannot be read ({exc})")
            return False
        print(f"  Table '{table}' ({len(columns)} columns):")
        for column in columns:
            key = " PRIMARY KEY" if column["pk"] else ""
            print(f"      {column['name']:<14} {column['type']:<14}{key}")
    return True


def show_system_info():
    print_title("SYSTEM INFORMATION")
    print(f"  Version          : {APP_VERSION}")
    print(f"  Database mode    : {db_mode_manager.current_mode}")
    print(f"  Database file    : {db_manager.db_path}")
    print(f"  Connection       : {'OK' if db_manager.test_connection() else 'FAILED'}")
    summary = stats_service.get_summary()
    if summary:
        print(f"  Books / users    : {summary['total_books']} / {summary['total_users']}")
        print(f"  Current loans    : {summary['current_loans']}")
    print(f"  Backups stored   : {len(backup_service.list_backups())}")
    print(f"  Operation log    : {FILE_PATHS['operation_log']}")
    print(f"  System log       : {FILE_PATHS['system_log']}")
    print(f"  Chart folder     : {FILE_PATHS['chart_dir']}")
    print(f"  Loan period      : {LOAN_PERIOD_DAYS} days")
    print(f"  Borrow limits    : regular {MAX_BORROW_REGULAR}, administrator {MAX_BORROW_ADMIN}")
    print(f"  Copies per book  : up to {MAX_COPIES_PER_USER_PER_BOOK} per user")
    print(f"  Default admin ID : {DEFAULT_ADMIN_ID} (change its password after first login)")
    pause()


def ask_new_password():
    while True:
        password = ask_password("Password (6-32 characters): ", validator.validate_password)
        confirmation = ask_password("Confirm password: ")
        if password != confirmation:
            print("  Passwords do not match. Try again.")
            continue
        return password


def login_flow():
    print_section("User login")
    sid = ask("Student ID (! to cancel): ", validator.validate_student_id)
    password = ask_password("Password: ")
    ok, message = auth_service.login(sid, password)
    print_result(ok, message)
    if not ok:
        pause()
        return None
    try:
        if auth_service.current_user.admin:
            result = show_admin_menu()
        else:
            result = show_user_menu()
    finally:
        auth_service.logout()
        print("\n  You have been logged out.")
    return result


def register_flow():
    print_section("User registration")
    print("  Enter the four required items. Type ! at any prompt to cancel.")
    sid = ask("Student ID (1-20 letters/digits): ", validator.validate_student_id)
    if user_service.get_user_by_id(sid) is not None:
        print_result(False, f"Student ID '{sid}' is already registered.")
        pause()
        return None
    name = ask("Name (Chinese or English, 1-20 characters): ", validator.validate_name)
    password = ask_new_password()
    tel = ask("Contact phone or email (optional, Enter to skip): ", validator.validate_contact, optional=True)
    ok, message = user_service.register_user(sid, name, password, tel=tel or None)
    print_result(ok, message)
    pause()
    return None


def build_main_menu():
    return Menu(
        "LIBRARY MANAGEMENT SYSTEM - MAIN MENU",
        [
            MenuItem("1", "l", "User login", login_flow),
            MenuItem("2", "r", "User registration", register_flow),
            MenuItem("3", "s", "System information", show_system_info),
            MenuItem("4", "h", "Help information", show_help_menu),
            MenuItem("5", "x", "Exit system", lambda: "exit"),
        ],
        footer_label=None,
        help_func=show_help_menu,
    )


def run_app():
    print_banner()
    report_database_status()
    log_system_event("SYSTEM_START", f"version {APP_VERSION} started")
    backup_service.start_periodic_backup()
    main_menu = build_main_menu()
    try:
        while main_menu.show() != "exit":
            pass
    except (EOFError, KeyboardInterrupt):
        print("\n  Input closed or interrupted.")
    finally:
        backup_service.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("SYSTEM_STOP", "normal shutdown")
    print("\nThank you for using the Library Management System. Goodbye!")
