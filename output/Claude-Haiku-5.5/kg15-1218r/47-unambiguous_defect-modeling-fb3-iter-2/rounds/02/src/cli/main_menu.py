"""Startup main menu: login, registration, system information and help."""
import getpass

from cli.admin_menu import run_admin_menu
from cli.menu_utils import ExitProgram, print_header, read_input, read_valid, run_menu, show_help
from cli.user_menu import run_user_menu
from config.database_mode import db_mode_manager
from config.settings import (ADMIN_BORROW_LIMIT, FILE_PATHS, LOAN_PERIOD_DAYS, LOG_FILE,
                             USER_BORROW_LIMIT)
from services.auth_service import auth_service
from services.user_service import user_service
from utils.database import db_manager
from utils.validators import validator


def _read_password(prompt):
    try:
        return getpass.getpass(prompt)
    except EOFError:
        raise ExitProgram()


def _login():
    print_header("LOG IN")
    sid = read_valid("Student ID (0 to cancel): ", validator.validate_student_id)
    if sid is None:
        return
    password = _read_password("Password: ")
    ok, msg = auth_service.login(sid, password)
    print(f"  {msg}")
    if not ok:
        return
    try:
        if auth_service.current_user.is_admin_user:
            run_admin_menu()
        else:
            run_user_menu()
    finally:
        auth_service.logout()


def _register():
    print_header("REGISTER NEW ACCOUNT")
    print("  Enter the requested details. Type 0 at any prompt to cancel.")
    sid = read_valid("Student ID: ", validator.validate_student_id)
    if sid is None:
        return
    name = read_valid("Name: ", validator.validate_name)
    if name is None:
        return
    password = read_valid("Password (6-32 characters): ", validator.validate_password, secret=True)
    if password is None:
        return
    confirm_pwd = _read_password("Confirm password: ")
    if confirm_pwd != password:
        print("  Passwords do not match. Registration cancelled.")
        return
    tel = read_valid("Contact (phone or email, Enter to skip): ", validator.validate_contact, optional=True)
    if tel is None:
        return
    ok, msg = user_service.register_user(sid, name, password, tel or None)
    print(f"  {msg}")


def _system_info():
    print_header("SYSTEM INFORMATION")
    print("  Application     : Library Management System")
    print(f"  Database mode   : {db_mode_manager.current_mode}")
    print(f"  Database file   : {db_manager.db_path}")
    connected = db_manager.test_connection()
    print(f"  Connection      : {'OK' if connected else 'FAILED'}")
    print(f"  Log file        : {LOG_FILE}")
    print(f"  Charts folder   : {FILE_PATHS['charts_dir']}")
    print(f"  Backup folder   : {FILE_PATHS['backup_dir']}")
    print(f"  Loan period     : {LOAN_PERIOD_DAYS} days")
    print(f"  Borrow limits   : regular users {USER_BORROW_LIMIT}, administrators {ADMIN_BORROW_LIMIT}")
    if connected:
        print("  Tables:")
        for table in ("user", "book", "user_book"):
            columns = db_manager.execute_query(f"PRAGMA table_info({table})")
            count = db_manager.execute_query(f"SELECT COUNT(*) AS c FROM {table}")[0]["c"]
            print(f"    {table} ({count} rows)")
            for column in columns:
                pk = " PRIMARY KEY" if column["pk"] else ""
                print(f"      - {column['name']} {column['type']}{pk}")


def _help():
    show_help(None)


def _exit():
    raise ExitProgram()


def run_main_menu():
    options = [
        ("1", "Log in", _login),
        ("2", "Register new account", _register),
        ("3", "System information", _system_info),
        ("4", "Help information", _help),
        ("5", "Exit system", _exit),
    ]
    run_menu("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", options,
             back_label="Exit system", help_topic="main")
