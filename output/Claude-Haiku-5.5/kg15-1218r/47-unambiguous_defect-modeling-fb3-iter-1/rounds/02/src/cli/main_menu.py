"""Main menu: login, registration, system information, help and exit."""
from cli.admin_menu import register_account_flow, run_admin_menu
from cli.console import (ExitProgram, Menu, Option, ask_valid, pause, prompt_password,
                         show_help_index, show_result)
from cli.user_menu import run_user_menu
from config.database_mode import db_mode_manager
from config.settings import APP_NAME, APP_VERSION, FILE_PATHS
from services.auth_service import auth_service
from utils.database import TABLE_NAMES, db_manager, describe_tables
from utils.validators import validator


def login_flow():
    print("\n--- User Login ---")
    student_id = ask_valid("Student ID: ", validator.validate_student_id)
    password = prompt_password("Password: ")
    ok, msg = auth_service.login(student_id, password)
    show_result(ok, msg)
    if not ok:
        pause()
        return
    try:
        if auth_service.current_user.is_administrator:
            run_admin_menu()
        else:
            run_user_menu()
    finally:
        auth_service.logout()
        print("You have been logged out.")


def system_info_flow():
    print(f"\n{APP_NAME} v{APP_VERSION}")
    print(f"Database mode : {db_mode_manager.current_mode}")
    print(f"Database file : {db_manager.db_path}")
    connected = db_manager.test_connection()
    print(f"Connection    : {'OK' if connected else 'FAILED'}")
    for table, columns in describe_tables().items():
        rows = db_manager.execute_query(f"SELECT COUNT(*) AS c FROM {table}")
        count = rows[0]["c"] if rows else "unavailable"
        print(f"\nTable '{table}' (records: {count})")
        for name, col_type, is_pk in columns:
            print(f"   {name:<14} {col_type:<12} {'PRIMARY KEY' if is_pk else ''}")
    print(f"\nLog file      : {FILE_PATHS['log_file']}")
    print(f"Charts folder : {FILE_PATHS['charts_dir']}")
    print(f"Backup folder : {FILE_PATHS['backup_dir']}")
    pause()


def build_main_menu():
    return Menu(f"MAIN MENU - {APP_NAME}", [
        Option("User login", login_flow, "l"),
        Option("User registration", register_account_flow, "r"),
        Option("System information", system_info_flow, "i"),
        Option("Help information", show_help_index, "h"),
        Option("Exit system", _exit_system, "x"),
    ], root=True)


def _exit_system():
    raise ExitProgram()


def run_main_menu():
    print("=" * 64)
    print(f" Welcome to the {APP_NAME} v{APP_VERSION}")
    print(" Type 'h' at any menu for help.")
    print("=" * 64)
    build_main_menu().run()
