"""Main menu: login, registration, system information, help and exit."""
from cli.admin_menu import run_admin_menu
from cli.common import (ask, ask_new_password, ask_secret, print_table, print_title,
                        run_menu, BackToPrevious, QuitProgram, ReturnToMain)
from cli.help_info import show_help_menu
from cli.user_menu import run_user_menu
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import REQUIRED_TABLES, db_manager
from utils.validators import validator


def do_login():
    sid = ask("Student ID: ")
    pwd = ask_secret("Password: ")
    ok, msg = auth_service.login(sid, pwd)
    print(msg)
    if not ok:
        return
    try:
        if auth_service.current_user.is_admin_user:
            run_admin_menu()
        else:
            run_user_menu()
    except BackToPrevious:
        print("You have been logged out.")
    finally:
        auth_service.logout()


def do_register():
    sid = ask("Student ID (4-10 letters/digits): ", validator=validator.validate_student_id)
    name = ask("Name: ", validator=validator.validate_name)
    pwd = ask_new_password()
    tel = ask("Contact phone or email (optional, Enter to skip): ",
              validator=validator.validate_tel, allow_empty=True)
    _, msg = user_service.register_user(sid, name, pwd, tel or None)
    print(msg)


def show_system_info():
    print_title("SYSTEM INFORMATION")
    connected = db_manager.test_connection()
    print(f"  Database mode    : {db_mode_manager.current_mode}")
    print(f"  Database file    : {db_manager.db_path}")
    print(f"  Connection       : {'OK' if connected else 'FAILED'}")
    for table in REQUIRED_TABLES:
        rows = db_manager.execute_query(f"SELECT COUNT(*) AS c FROM {table}")
        count = rows[0]["c"] if rows else "unavailable"
        print(f"  Rows in '{table}'".ljust(21) + f": {count}")
    print(f"  Registered users : {user_service.count_users()}")
    print(f"  Catalogued books : {book_service.count_books()}")
    print(f"  Log file         : {FILE_PATHS['log_file']}")
    print(f"  Backup folder    : {FILE_PATHS['backup_dir']}")
    print(f"  Chart folder     : {FILE_PATHS['charts_dir']}")


def exit_system():
    raise QuitProgram()


def run_main_menu():
    options = [
        ("1", "l", "Log in", do_login),
        ("2", "r", "Register a new account", do_register),
        ("3", "i", "System information", show_system_info),
        ("4", None, "Help information", show_help_menu),
        ("0", "x", "Exit system", exit_system),
    ]
    while True:
        try:
            run_menu("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", options, allow_back=False)
        except ReturnToMain:
            continue
