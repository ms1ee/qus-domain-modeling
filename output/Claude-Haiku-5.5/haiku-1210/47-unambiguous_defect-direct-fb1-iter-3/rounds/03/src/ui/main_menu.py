"""Main menu: login, registration, system information and exit."""
import sys

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.user_service import user_service
from ui.admin_menu import run_admin_menu
from ui.console import (
    ExitApplication,
    ask,
    ask_password,
    print_header,
    run_menu,
)
from ui.user_menu import run_user_menu
from utils.database import db_manager
from utils.validators import validator


def _login():
    print_header("USER LOGIN")
    sid = ask("Student ID", validator_func=validator.validate_student_id)
    password = ask_password("Password")
    ok, message = auth_service.login(sid, password)
    print(message)
    if not ok:
        return
    try:
        if auth_service.is_admin():
            run_admin_menu()
        else:
            run_user_menu()
    finally:
        auth_service.logout()


def _register():
    print_header("USER REGISTRATION")
    sid = ask("Student ID (4-20 letters/digits)", validator_func=validator.validate_student_id)
    name = ask("Name (1-20 characters)", validator_func=validator.validate_name)
    while True:
        password = ask_password("Password (6-20 characters)", validator_func=validator.validate_password)
        confirm = ask_password("Confirm password")
        if password != confirm:
            print("Passwords do not match. Please try again.")
            continue
        break
    tel = ask("Contact (phone or email, optional)", required=False,
              validator_func=validator.validate_tel)
    ok, message = user_service.register_user(sid, name, password, tel or None)
    print(("SUCCESS: " if ok else "FAILED: ") + message)


def _system_info():
    print_header("SYSTEM INFORMATION")
    print(f"Python version : {sys.version.split()[0]}")
    print("Database mode  : SQLite")
    print(f"Database file  : {db_manager.db_path}")
    print(f"Log file       : {FILE_PATHS['log_file']}")
    status = db_manager.test_connection()
    print(f"Connection     : {'OK' if status else 'FAILED'}")
    for table in ("user", "book", "user_book"):
        cols = db_manager.get_table_structure(table)
        print(f"\nTable '{table}' ({len(cols)} columns):")
        for col in cols:
            flags = []
            if col.get("pk"):
                flags.append("PRIMARY KEY")
            if col.get("notnull"):
                flags.append("NOT NULL")
            print(f"  {str(col.get('name')):<16} {str(col.get('type')):<14} {' '.join(flags)}".rstrip())


def _exit():
    raise ExitApplication()


def run_main_menu():
    options = [
        ("1", "l", "Login", _login),
        ("2", "r", "Register a new account", _register),
        ("3", "i", "System information", _system_info),
        ("4", "x", "Exit system", _exit),
    ]
    run_menu("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", options, back_label="Exit system")
