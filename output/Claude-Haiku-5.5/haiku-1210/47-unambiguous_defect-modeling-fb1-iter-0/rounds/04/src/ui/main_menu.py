"""Main menu: login, registration, system information, help and exit."""
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui.admin_menu import admin_menu
from ui.console import ask, ask_password, confirm, pause, print_header, run_menu
from ui.forms import ask_new_user_details
from ui.help import show_help_topics
from ui.user_menu import user_menu
from utils.database import db_manager
from utils.validators import validator


def login_flow():
    student_id = ask("Student ID", validator.validate_student_id)
    if student_id is None:
        return
    password = ask_password("Password")
    if password is None:
        return
    ok, message = auth_service.login(student_id, password)
    print(f"  {message}")
    if not ok:
        pause()
        return
    try:
        if auth_service.is_admin():
            admin_menu()
        else:
            user_menu()
    finally:
        auth_service.logout()
        print("  You have logged out.")


def register_flow():
    details = ask_new_user_details()
    if details is None:
        return
    ok, message = user_service.register_user(
        details["student_id"], details["name"], details["password"], details["tel"])
    print(f"  {message}")
    pause()


def system_information():
    print_header("SYSTEM INFORMATION")
    print(f"  Database mode : {db_mode_manager.mode or 'sqlite'}")
    print(f"  Database file : {db_manager.db_path}")
    print(f"  Connection    : {'OK' if db_manager.test_connection() else 'FAILED'}")
    for table, ok in db_manager.check_tables().items():
        print(f"  Table {table:<9}: {'accessible' if ok else 'NOT accessible'}")
        if ok:
            columns = ", ".join(col["name"] for col in db_manager.describe_table(table))
            print(f"                  columns: {columns}")
    summary = stats_service.get_summary()
    if summary:
        print(f"  Books / users : {summary['total_books']} / {summary['total_users']}")
        print(f"  Loans / reservations : {summary['active_loans']} / {summary['active_reservations']}")
    print(f"  Log file      : {FILE_PATHS['log_file']}")
    print(f"  Charts folder : {FILE_PATHS['charts_dir']}")
    print(f"  Backup folder : {FILE_PATHS['backup_dir']}")
    pause()


def main_menu():
    while True:
        run_menu(
            "LIBRARY MANAGEMENT SYSTEM - MAIN MENU",
            [
                ("l", "User login", login_flow),
                ("n", "User registration", register_flow),
                ("i", "System information", system_information),
                ("h", "Help information", show_help_topics),
            ],
            back_label="Exit system",
        )
        if confirm("Are you sure you want to exit the system?"):
            return
