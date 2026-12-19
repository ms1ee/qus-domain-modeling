"""Top-level main menu: login, registration, system information, help and exit."""
from config.settings import APP_NAME, APP_VERSION, DATABASE_CONFIG, FILE_PATHS, LOAN_LIMITS, LOAN_PERIOD_DAYS
from cli.admin_menu import admin_menu
from cli.console import EXIT, Menu, ask, banner, pause, read_password, show_result
from cli.help_menu import help_menu
from cli.user_menu import user_menu
from cli.user_mgmt_menu import register_flow
from services.auth_service import auth_service


def login_action():
    banner("USER LOGIN")
    student_id = ask("Student ID (Enter to cancel): ")
    if not student_id:
        return None
    password = read_password("Password: ")
    ok, message = auth_service.login(student_id, password)
    show_result(ok, message)
    if not ok:
        pause()
        return None
    result = None
    try:
        if auth_service.current_user.is_admin:
            from cli.admin_menu import admin_menu as open_admin
            result = open_admin()
        else:
            result = user_menu()
    finally:
        auth_service.logout()
        print("You have been logged out.")
    return EXIT if result == EXIT else None


def system_info_action():
    banner("SYSTEM INFORMATION")
    print(f"Application      : {APP_NAME} v{APP_VERSION}")
    print(f"Database mode    : {DATABASE_CONFIG['mode']} (SQLite)")
    print(f"Database file    : {FILE_PATHS['db_file']}")
    print(f"Log file         : {FILE_PATHS['log_file']}")
    print(f"Chart directory  : {FILE_PATHS['chart_dir']}")
    print(f"Backup directory : {FILE_PATHS['backup_dir']}")
    print(f"Loan period      : {LOAN_PERIOD_DAYS} days")
    print(f"Borrow limits    : regular users {LOAN_LIMITS['user']}, administrators {LOAN_LIMITS['admin']}")
    pause()
    return None


def exit_action():
    return EXIT


def main_menu():
    menu = Menu(
        f"{APP_NAME.upper()} - MAIN MENU",
        [
            ("l", "User login", login_action),
            ("r", "User registration", register_flow),
            ("i", "System information", system_info_action),
            ("h", "Help", help_menu),
            ("x", "Exit system", exit_action),
        ],
        help_topic="general",
        allow_back=False,
    )
    return menu.run()
