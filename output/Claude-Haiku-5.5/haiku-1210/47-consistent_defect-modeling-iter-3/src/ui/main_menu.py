"""Main menu: login, registration, system information, help and exit."""
from config.database_mode import db_mode_manager
from config.settings import APP_NAME, APP_VERSION, FILE_PATHS
from services.auth_service import auth_service
from services.user_service import user_service
from ui import admin_menu, circulation_menu, help_screen
from ui.console import (NavigationSignal, ask_field, ask_password, print_result, print_title,
                        read_choice, read_secret, run_action)
from utils.database import show_database_status
from utils.validators import validator


def _print_main_menu():
    print_title(f"{APP_NAME} v{APP_VERSION}")
    print("  MAIN MENU")
    print("  [1] Login                  (l)")
    print("  [2] Register new account   (g)")
    print("  [3] System information     (i)")
    print("  [4] Help                   (?)")
    print("  [0] Exit system            (q)")
    print("  [h] Shortcut keys")


def _login():
    sid = ask_field("Student ID", validator.validate_student_id)
    pwd = read_secret("Password")
    ok, msg = auth_service.login(sid, pwd)
    print_result(ok, msg)
    if not ok:
        return
    try:
        if auth_service.is_admin():
            from ui.admin_menu import run_admin_menu
            run_admin_menu()
        else:
            circulation_menu.run_user_dashboard()
    finally:
        auth_service.logout()


def _register():
    sid = ask_field("Student ID", validator.validate_student_id)
    name = ask_field("Name", validator.validate_name)
    pwd = ask_password("Password", confirm=True)
    tel = ask_field("Contact (phone or e-mail)", validator.validate_tel, optional=True)
    ok, msg = user_service.register_user(sid, name, pwd, tel)
    print_result(ok, msg)


def _system_info():
    print_title("SYSTEM INFORMATION")
    print(f"  Application : {APP_NAME} v{APP_VERSION}")
    show_database_status()
    print(f"  Operation log : {FILE_PATHS['operation_log']}")
    print(f"  System log    : {FILE_PATHS['system_log']}")
    print(f"  Backup folder : {FILE_PATHS['backup_dir']}")
    print(f"  Chart folder  : {FILE_PATHS['chart_dir']}")


def _help():
    help_screen.show_help()


def run_main_menu():
    handlers = {
        "1": _login, "l": _login,
        "2": _register, "g": _register,
        "3": _system_info, "i": _system_info,
        "4": _help, "?": _help,
    }
    while True:
        try:
            _print_main_menu()
            choice = read_choice("Select an option: ")
            if choice in ("0", "q", "exit"):
                print("  Goodbye!")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("  Invalid option. Please try again.")
                continue
            run_action(handler)
        except NavigationSignal:
            continue
        except (EOFError, KeyboardInterrupt):
            print("\n  Goodbye!")
            return
