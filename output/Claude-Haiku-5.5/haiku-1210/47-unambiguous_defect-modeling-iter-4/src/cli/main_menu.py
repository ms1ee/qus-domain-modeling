"""Main menu: login, registration, system information, help and exit."""
from cli import help_text
from cli.admin_menu import make_admin_menu, prompt_new_user
from cli.menu import Menu, MenuOption
from cli.prompts import ask, ask_password, pause, print_header, print_result
from cli.user_menu import make_user_menu
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.data_service import auto_backup_scheduler
from utils.database import db_manager


def login_action():
    print_header("Login")
    sid = ask("Student ID: ")
    password = ask_password("Password: ")
    ok, message = auth_service.login(sid, password)
    print_result(ok, message)
    if not ok:
        pause()
        return None
    user = auth_service.current_user
    menu = make_admin_menu() if user.is_admin else make_user_menu()
    try:
        result = menu.run()
    finally:
        auth_service.logout()
    return "exit" if result == "exit" else None


def register_action():
    print_header("New user registration")
    print_result(*prompt_new_user())
    pause()
    return None


def system_info_action():
    print_header("System information")
    print(f"Database mode   : {db_mode_manager.current_mode or db_mode_manager.select_database_mode()}")
    print(f"Database file   : {db_manager.db_path}")
    print(f"Connection      : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"Log file        : {FILE_PATHS['log_file']}")
    print(f"Charts folder   : {FILE_PATHS['charts_dir']}")
    print(f"Backup folder   : {FILE_PATHS['backup_dir']}")
    for table, columns in db_manager.get_table_structure().items():
        names = ", ".join(f"{col['name']} {col['type']}" for col in columns)
        print(f"Table {table:<10}: {names}")
    pause()
    return None


def help_action():
    help_text.show_help()
    return None


def build_main_menu() -> Menu:
    return Menu(
        "Library Management System - Main Menu",
        [
            MenuOption("1", "l", "Login", login_action),
            MenuOption("2", "r", "Register a new account", register_action),
            MenuOption("3", "i", "System information", system_info_action),
            MenuOption("4", "?", "Help", help_action),
            MenuOption("5", "x", "Exit system", lambda: "exit"),
        ],
        back_label="Exit system",
    )
