"""Main menu: login, registration, system information and startup."""
from config.database_mode import db_mode_manager
from config.settings import (
    APP_NAME,
    APP_VERSION,
    DB_PATH,
    FILE_PATHS,
    LOAN_LIMIT,
    LOAN_PERIOD_DAYS,
    LOW_STOCK_THRESHOLD,
)
from services.auth_service import auth_service
from services.backup_service import backup_service
from ui.account_flows import read_password, register_user_flow
from ui.admin_menu import run_admin_menu
from ui.console import (
    ExitRequested,
    Menu,
    ask_value,
    print_error,
    print_header,
    print_info,
    print_result,
    print_success,
)
from ui.help import show_help_menu
from ui.user_menu import run_user_menu
from utils.database import db_manager, report_database_status
from utils.validators import validator


def login_flow():
    """Authenticate and route to the administrator or regular user menu."""
    student_id = ask_value("Student ID: ", validator.validate_student_id)
    password = read_password("Password: ")
    ok, message = auth_service.login(student_id, password)
    if not ok:
        print_error(message)
        return
    print_success(message)
    try:
        if auth_service.current_user.is_admin:
            run_admin_menu()
        else:
            run_user_menu()
    finally:
        auth_service.logout()
        print_info("You have been logged out.")


def show_system_info():
    print_header("SYSTEM INFORMATION")
    print(f"  Application     : {APP_NAME} v{APP_VERSION}")
    print(f"  Database mode   : {db_mode_manager.current_mode or 'not selected'}")
    print(f"  Database file   : {DB_PATH}")
    print(f"  Connection      : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"  Log file        : {FILE_PATHS['log_file']}")
    print(f"  Charts folder   : {FILE_PATHS['charts_dir']}")
    print(f"  Backup folder   : {FILE_PATHS['backup_dir']}")
    print(f"  Loan limit      : {LOAN_LIMIT} books per user")
    print(f"  Loan period     : {LOAN_PERIOD_DAYS} days")
    print(f"  Low stock alert : fewer than {LOW_STOCK_THRESHOLD} copies")
    current = auth_service.current_user
    print(f"  Current session : {current.name + ' (' + current.studentId + ')' if current else 'not logged in'}")


def _exit_system():
    raise ExitRequested()


def run_app():
    """Startup sequence and main menu loop."""
    print_header(f"{APP_NAME} v{APP_VERSION}")
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    if not report_database_status():
        print_error("Database check reported problems. Some functions may be unavailable.")
    backup_service.start_auto_backup()
    Menu(
        "MAIN MENU",
        [
            ("1", "lo", "User login", login_flow),
            ("2", "rg", "User registration", lambda: print_result(_register_result())),
            ("3", "si", "System information", show_system_info),
            ("4", "he", "Help information", show_help_menu),
            ("5", "ex", "Exit system", _exit_system),
        ],
        help_callback=show_help_menu,
        back_label="Exit system",
    ).run()
    print_info("Thank you for using the library management system. Goodbye!")


def _register_result():
    """Adapter so the registration flow's boolean result can be printed as a result tuple."""
    register_user_flow()
    return (False, "") if False else (True, "") if False else None
