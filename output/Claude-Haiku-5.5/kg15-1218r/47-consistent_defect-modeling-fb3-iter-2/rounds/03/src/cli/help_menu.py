"""Help screens and system information."""

from config.database_mode import db_mode_manager
from config.settings import APP_NAME, APP_VERSION, FILE_PATHS
from cli.console import Menu, MenuItem, pause, print_section
from services.backup_service import backup_service
from services.user_service import DEFAULT_ADMIN_ID, DEFAULT_ADMIN_PASSWORD
from utils.database import DatabaseError, db_manager


def show_input_format() -> None:
    print_section("Input format instructions")
    print("  Student ID : 1-20 characters, letters and digits only (e.g. S2024001)")
    print("  Name       : 1-20 characters, Chinese or English letters, spaces, dots, hyphens")
    print("  Password   : 6-40 characters (stored as an MD5 hash)")
    print("  Contact    : optional, up to 30 characters (phone number or e-mail)")
    print("  Book ID    : 1-30 characters, letters, digits, '-', '_' or '.' (ISBN recommended)")
    print("  Book title : 1-30 characters; Author: 1-20; Category: up to 10; Publisher: up to 30")
    print("  Date       : YYYY-MM-DD (e.g. 2024-03-15); must be a real calendar date")
    print("  Quantity   : whole number, zero or greater")
    print("  Import file: JSON (list of objects) or CSV with a header row")
    pause()


def show_functions() -> None:
    print_section("Function descriptions")
    print("  Regular users : borrow books, return books, reserve out-of-stock books,")
    print("                  view circulation history, search books, view book status.")
    print("  Administrators: manage users (CRUD, permissions), manage books (CRUD, import/export),")
    print("                  manage circulation, view statistics and charts, back up/restore data.")
    print("  Limits        : regular users may hold 5 books, administrators 10; a user may hold")
    print("                  only one copy of the same title at a time; loan period is 30 days.")
    print("  Reservations  : only for books with no copies available; queue is first-come first-served.")
    print("  Logs          : logs/operation.log (business operations), logs/system.log (events, errors).")
    pause()


def show_shortcuts() -> None:
    print_section("Shortcut keys")
    print("  Every menu option can be chosen by its number or its letter shortcut.")
    print("  Main menu     : 1/l login, 2/r register, 3/i system info, 4/h help, 0/x exit")
    print("  User menu     : 1/b borrow, 2/r return, 3/v reserve, 4/m history,")
    print("                  5/s search books, 6/d book status, 0 logout")
    print("  Administrator : 1/u users, 2/k books, 3/c circulation, 4/t statistics,")
    print("                  5/d data, 6/p regular user functions, 0 logout")
    print("  Anywhere      : '?' lists the shortcut keys of the current menu;")
    print("                  '0' or 'back' returns to the previous menu;")
    print("  Prompts       : type '!back' at any input prompt to cancel the operation.")
    pause()


def show_default_account() -> None:
    print_section("Default administrator account")
    print(f"  Student ID : {DEFAULT_ADMIN_ID}")
    print(f"  Password   : {DEFAULT_ADMIN_PASSWORD}")
    print("  This account is created automatically when no administrator exists.")
    print("  Change its password via Administrator menu > User management > Update user information.")
    pause()


def show_system_info() -> None:
    print_section("System information")
    print(f"  Application : {APP_NAME} v{APP_VERSION}")
    print(f"  Database    : {db_mode_manager.current_mode or 'sqlite'} ({db_manager.db_path})")
    status = "Connected" if db_manager.test_connection() else "NOT AVAILABLE"
    print(f"  Connection  : {status}")
    try:
        structure = db_manager.describe_tables()
    except DatabaseError:
        structure = {}
        print("  Table information unavailable.")
    for table, columns in structure.items():
        print(f"  Table '{table}':")
        for column in columns:
            pk_flag = " (PK)" if column.get("pk") else ""
            print(f"      {column['name']:<14} {column['type'] or 'TEXT'}{pk_flag}")
    print(f"  Backups     : {len(backup_service.list_backups())} file(s) in {FILE_PATHS['backup_dir']}")
    print(f"  Logs        : {FILE_PATHS['log_dir']}")
    pause()


def run_help_menu() -> None:
    Menu("HELP", [
        MenuItem("1", "i", "Input format instructions", show_input_format),
        MenuItem("2", "f", "Function descriptions", show_functions),
        MenuItem("3", "k", "Shortcut keys", show_shortcuts),
        MenuItem("4", "a", "Default administrator account", show_default_account),
    ], back_label="Back to main menu").run()
