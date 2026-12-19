"""Top-level interactive application: main menu, login, registration and system information."""
from cli.admin_menu import run_admin_menu
from cli.forms import prompt_new_password, prompt_student_id, read_secret
from cli.menu import MenuItem, print_header, prompt_valid, run_menu, show_help, show_result
from cli.user_menu import run_user_menu
from config import settings
from config.database_mode import db_mode_manager
from services.auth_service import auth_service
from services.user_service import user_service
from utils.database import db_manager
from utils.validators import validator


def login_flow():
    sid = prompt_student_id("Student ID: ")
    password = read_secret("Password: ")
    ok, message = auth_service.login(sid, password)
    print(f"[{'SUCCESS' if ok else 'FAILED'}] {message}")
    if not ok:
        return
    try:
        if auth_service.is_admin():
            run_admin_menu()
        else:
            run_user_menu()
    finally:
        auth_service.logout()
        print("You have been logged out.")


def register_flow():
    sid = prompt_student_id()
    name = prompt_valid("Name (1-20 characters): ", validator.validate_name)
    password = prompt_new_password()
    tel = prompt_valid("Contact (optional phone or e-mail, Enter to skip): ",
                       validator.validate_tel, optional=True)
    show_result(user_service.register_user(sid, name, password, tel))


def system_info():
    print_header("SYSTEM INFORMATION")
    print(f"  Version            : {settings.SYSTEM_VERSION}")
    print(f"  Database mode      : {db_mode_manager.current_mode}")
    print(f"  Database file      : {db_manager.db_path}")
    print(f"  Connection test    : {'OK' if db_manager.test_connection() else 'FAILED'}")
    status = db_manager.table_status()
    for table, count in status.items():
        state = "accessible" if count is not None else "NOT accessible"
        print(f"  Table {table:<10}: {state}, rows={count}")
    structure = db_manager.get_table_structure()
    for table, columns in structure.items():
        if not columns:
            continue
        print(f"\n  Structure of '{table}':")
        for column in columns:
            print(f"    - {column['name']:<14} {column['type']:<14}"
                  f"{' PRIMARY KEY' if column['pk'] else ''}")
    print(f"\n  Data directory     : {settings.DATA_DIR}")
    print(f"  Log directory      : {settings.LOG_DIR}")
    print(f"  Backup directory   : {settings.BACKUP_DIR}")
    print(f"  Charts directory   : {settings.CHARTS_DIR}")
    print(f"  Logged in as       : {auth_service.actor()}")


def print_banner():
    print("\n" + "#" * 64)
    print("#" + "LIBRARY MANAGEMENT SYSTEM".center(62) + "#")
    print("#" + f"version {settings.SYSTEM_VERSION}".center(62) + "#")
    print("#" * 64)
    print("Type ? at any menu for help. Type 'back' at any prompt to cancel.")


def run():
    print_banner()
    run_menu(
        "MAIN MENU",
        [
            MenuItem("Login", "l", login_flow),
            MenuItem("Register a new account", "r", register_flow),
            MenuItem("System information", "i", system_info),
            MenuItem("Help", "h", show_help),
        ],
        back_label="Exit system",
    )
