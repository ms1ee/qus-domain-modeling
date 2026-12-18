"""Main menu: login, registration, system information and exit."""
from cli.admin_menu import run_admin_menu
from cli.console import (
    ask_password,
    ask_password_confirm,
    ask_text,
    choose,
    confirm,
    pause,
    print_header,
    print_section,
    safe_call,
    show_result,
)
from cli.user_menu import run_user_menu
from config.database_mode import db_mode_manager
from config.settings import (
    BACKUP_INTERVAL_HOURS,
    FILE_PATHS,
    LOAN_PERIOD_DAYS,
    LOW_STOCK_THRESHOLD,
    MAX_BORROW_LIMIT,
    RESERVATION_LIMIT,
)
from services.auth_service import auth_service
from services.user_service import user_service
from utils.database import db_manager
from utils.validators import validator


def run_main_menu():
    while True:
        choice = choose(
            "MAIN MENU",
            [
                ("l", "User login", "login"),
                ("r", "User registration", "register"),
                ("i", "System information", "info"),
                ("x", "Exit system", "exit"),
            ],
            back_label="Exit system",
        )
        if choice in (None, "exit"):
            if confirm("Are you sure you want to exit the system?"):
                return
            continue
        if choice == "login":
            safe_call(login_flow)
        elif choice == "register":
            safe_call(register_flow)
        elif choice == "info":
            safe_call(show_system_info)


def login_flow():
    print_header("USER LOGIN")
    print("Enter 0 at the student ID prompt to return to the main menu.")
    student_id = ask_text("Student ID", validate=validator.validate_student_id)
    if student_id is None:
        return
    password = ask_password("Password")
    ok, message = auth_service.login(student_id, password)
    show_result(ok, message)
    if not ok:
        pause()
        return
    if auth_service.is_admin():
        run_admin_menu()
    else:
        run_user_menu()
    auth_service.logout()


def register_flow():
    print_header("USER REGISTRATION")
    print("Provide the four required items. Enter 0 at any prompt to cancel.")
    student_id = ask_text("Student ID (letters/digits, max 20)", validate=validator.validate_student_id)
    if student_id is None:
        return
    name = ask_text("Name (1-20 characters)", validate=validator.validate_name)
    if name is None:
        return
    password = ask_password_confirm("Password", validator.validate_password)
    if password is None:
        print("Registration cancelled.")
        return
    tel = ask_text("Contact (phone or e-mail, optional)", validate=validator.validate_contact, required=False)
    if tel is None:
        return
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    show_result(ok, message)
    pause()


def show_system_info():
    print_header("SYSTEM INFORMATION")
    print(f"Database mode    : {db_mode_manager.mode or 'sqlite'}")
    print(f"Database file    : {db_manager.db_path}")
    print(f"Log file         : {FILE_PATHS['log_file']}")
    print(f"Charts directory : {FILE_PATHS['charts_dir']}")
    print(f"Backup directory : {FILE_PATHS['backup_dir']}")
    print(f"Loan period      : {LOAN_PERIOD_DAYS} days; max books per user: {MAX_BORROW_LIMIT}")
    print(f"Reservation cap  : {RESERVATION_LIMIT}; low-stock threshold: {LOW_STOCK_THRESHOLD}")
    print(f"Automatic backup : every {BACKUP_INTERVAL_HOURS} hours")
    print_section("Table structure")
    for line in db_manager.describe_tables():
        print(line)
    pause()
