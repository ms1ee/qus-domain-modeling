"""Main menu, login, registration, system information and help."""
from __future__ import annotations

import getpass
import sys

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.user_service import user_service
from ui.admin_menu import admin_menu
from ui.forms import ask_registration
from ui.menu import MenuItem, ask, confirm, pause, print_banner, run_menu, show_result
from ui.user_menu import user_menu
from utils.database import TABLE_NAMES, db_manager
from utils.validators import validator


def login_action() -> None:
    print_banner("LOGIN")
    student_id = ask("Student ID", validator.validate_student_id)
    if student_id is None:
        return None
    password = getpass.getpass("Password: ")
    ok, message = auth_service.login(student_id, password)
    show_result(ok, message)
    return None


def register_action() -> None:
    print_banner("USER REGISTRATION")
    form = ask_registration()
    if form is None:
        return None
    ok, message = user_service.register_user(*form)
    show_result(ok, message)
    return None


def system_info_action() -> None:
    print_banner("SYSTEM INFORMATION")
    print(f"Python version : {sys.version.split()[0]}")
    print(f"Database       : SQLite ({db_manager.db_path})")
    status = "Connected" if db_manager.test_connection() else "NOT connected"
    print(f"Connection     : {status}")
    print(f"Log directory  : {FILE_PATHS['log_dir']}")
    print(f"Backup folder  : {FILE_PATHS['backup_dir']}")
    print(f"Chart folder   : {FILE_PATHS['charts_dir']}")
    try:
        for table in TABLE_NAMES:
            count = db_manager.execute_query(f"SELECT COUNT(*) AS c FROM {table}")[0]["c"]
            columns = db_manager.get_table_info(table)
            print(f"\nTable '{table}' ({count} rows)")
            for column in columns:
                print(f"   {column['name']:<14} {(column['type'] or ''):<12}"
                      f"{' PRIMARY KEY' if column['pk'] else ''}")
    except Exception as exc:
        print(f"Unable to read table information: {exc}")
    pause()
    return None


def _help_inputs() -> None:
    print_banner("INPUT FORMAT INSTRUCTIONS")
    print("Student ID : 1-20 letters or digits, no spaces or special characters.")
    print("Name       : 1-20 characters (Chinese characters, letters, spaces, . - ').")
    print("Password   : 6-40 characters. Stored as an MD5 hash, never in plain text.")
    print("Contact    : phone number (digits, +, -, spaces) or e-mail address, max 30 characters.")
    print("Book ID    : 1-30 letters, digits or hyphens (ISBN recommended). Must be unique.")
    print("Title      : 1-30 characters.   Author: 1-20 characters.")
    print("Category   : up to 10 characters.   Publisher: up to 30 characters.")
    print("Dates      : YYYY-MM-DD, must be a real calendar date (e.g. 2024-02-29).")
    print("Stock      : whole number, 0 or greater.")
    print("Type 'cancel' at any prompt to abort the operation.")
    pause()


def _help_functions() -> None:
    print_banner("FUNCTION DESCRIPTIONS")
    print("Regular users : borrow (max 5 books, max 2 copies of one title), return,")
    print("                reserve an out-of-stock book (queue), search, book status,")
    print("                and circulation history.")
    print("Administrators: user management (add/list/update/delete/privileges),")
    print("                book management (add/update/delete/search/status),")
    print("                circulation management (loans, reservations, on-behalf actions),")
    print("                system statistics and charts (PNG in data/charts),")
    print("                data import/export (JSON/CSV), backup and restore.")
    print("Default administrator: ID 'admin', password 'admin123'. Change it by")
    print("creating a new administrator and deleting the default one.")
    pause()


def _help_shortcuts() -> None:
    print_banner("SHORTCUT KEYS")
    print("Enter the item number or its shortcut letter shown in brackets.")
    print("0  : go back to the previous menu (Logout in the role menus)")
    print("?  : show shortcut help")
    print("Main menu: l login, r register, i system information, h help, x exit")
    print("User menu: b borrow, t return, v reserve, s search, k book status, m history, o logout")
    print("Admin menu: u users, g books, c circulation, t statistics, d data, r user functions, o logout")
    pause()


def help_action() -> None:
    run_menu("HELP", [
        MenuItem("1", "Input format instructions", _help_inputs),
        MenuItem("2", "Function descriptions", _help_functions),
        MenuItem("3", "Shortcut key prompts", _help_shortcuts),
    ])
    return None


def exit_action() -> str | None:
    if confirm("Are you sure you want to exit the system?"):
        return "exit"
    return None


def _main_items() -> list[MenuItem]:
    return [
        MenuItem("l", "Login", login_action),
        MenuItem("r", "Register a new account", register_action),
        MenuItem("i", "System information", system_info_action),
        MenuItem("h", "Help", help_action),
        MenuItem("x", "Exit system", exit_action),
    ]


def run_application() -> None:
    """Top-level loop: main menu for guests, role menus for logged-in users."""
    while True:
        user = auth_service.current_user
        if user is None:
            result = run_menu("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", _main_items(), back_label="Refresh")
        elif user.is_admin:
            result = admin_menu()
        else:
            result = user_menu()
        if result == "exit":
            return
        if auth_service.current_user is not None and result in ("logout", None):
            auth_service.logout()
            print("You have been logged out.")
