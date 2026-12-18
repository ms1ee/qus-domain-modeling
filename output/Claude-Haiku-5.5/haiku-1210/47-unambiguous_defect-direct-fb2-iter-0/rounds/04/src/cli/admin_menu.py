"""Top-level menus: main menu, login, registration, administrator menus and system tools."""
import os
import sys

from cli.book_menu import book_management_menu
from cli.circulation_menu import circulation_management_menu, user_functions_menu
from cli.common import (EXIT, MenuItem, ask, ask_new_password, ask_secret, ask_valid,
                        confirm, pause, print_header, print_table, run_menu,
                        show_help_menu, show_result, CANCEL_TOKEN)
from config.database_mode import db_mode_manager
from config.settings import APP_NAME, APP_VERSION, BUSINESS_RULES, FILE_PATHS
from services.auth_service import auth_service, current_actor
from services.backup_service import backup_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import db_manager, describe_database
from utils.validators import validator


# ---------------------------------------------------------------- account flows

def register_flow(prompt_admin=False, force_admin=False):
    """Register a new account. Returns True/False, or None if cancelled."""
    print_header("USER REGISTRATION")
    print("Type / at any prompt to cancel.")
    sid = ask_valid("Student ID (3-10 letters or digits)", validator.validate_student_id)
    if sid is None:
        print("Registration cancelled.")
        return None
    if user_service.get_user_by_id(sid) is not None:
        show_result(False, f"Student ID '{sid}' is already registered.")
        pause()
        return False
    name = ask_valid("Name (1-20 characters)", validator.validate_name)
    if name is None:
        print("Registration cancelled.")
        return None
    password = ask_new_password()
    if password is None:
        print("Registration cancelled.")
        return None
    tel = ask_valid("Contact phone/email (optional, Enter to skip)", validator.validate_tel, optional=True)
    if tel is None:
        print("Registration cancelled.")
        return None
    ok, msg = user_service.register_user(sid, name, password, tel or None)
    if not ok:
        show_result(False, msg)
        pause()
        return False
    grant = force_admin
    if prompt_admin and not force_admin:
        grant = ask("Grant administrator rights to this account? (y/N): ").lower() in ("y", "yes")
    if grant:
        ok2, msg2 = user_service.set_user_role(sid, True, None if force_admin else current_actor())
        msg = f"{msg} {msg2}" if ok2 else f"{msg} {msg2}"
    show_result(True, msg)
    pause()
    return True


def login_flow():
    print_header("LOGIN")
    sid = ask_valid("Student ID", validator.validate_student_id)
    if sid is None:
        return None
    password = ask_secret("Password: ")
    ok, msg = auth_service.login(sid, password)
    show_result(ok, msg)
    if not ok:
        pause()
        return None
    result = admin_menu() if auth_service.is_admin() else user_functions_menu()
    auth_service.logout()
    print("You have been logged out.")
    return EXIT if result == EXIT else None


def show_system_info():
    print_header("SYSTEM INFORMATION")
    print(f"  Application     : {APP_NAME} v{APP_VERSION}")
    print(f"  Python          : {sys.version.split()[0]}")
    print(f"  Database mode   : {db_mode_manager.current_mode or 'not selected'}")
    print(f"  Database file   : {db_manager.db_path}")
    connected = db_manager.test_connection()
    print(f"  Connection      : {'connected' if connected else 'NOT CONNECTED'}")
    print(f"  Log file        : {FILE_PATHS['log_file']}")
    print(f"  Backup folder   : {FILE_PATHS['backup_dir']} ({len(backup_service.list_backups())} backup(s))")
    print(f"  Charts folder   : {FILE_PATHS['charts_dir']}")
    print(f"  Periodic backup : {'running' if backup_service.is_periodic_running() else 'stopped'}")
    print("\n  Table structure:")
    print(describe_database())
    pause()


def bootstrap_admin_if_needed():
    """Make sure at least one administrator exists, creating the first one if needed."""
    while True:
        count = user_service.count_admins()
        if count is None:
            print("Warning: could not verify administrator accounts. Check the database connection.")
            return
        if count > 0:
            return
        print_header("FIRST-TIME SETUP")
        print("No administrator account exists. Create the first administrator to continue.")
        register_flow(force_admin=True)


# ---------------------------------------------------------------- user management

def _list_users_flow():
    print_header("REGISTERED USERS")
    users = user_service.get_all_users()
    print_table(["Student ID", "Name", "Role", "Contact", "Created"],
                [[u["StudentId"], u["Name"],
                  "Administrator" if int(u["IsAdmin"] or 0) == 1 else "Regular user",
                  u["tel"] or "-", u["CreateTime"]] for u in users])
    pause()


def _view_user_flow():
    sid = ask_valid("Student ID", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, f"User '{sid}' was not found.")
        pause()
        return
    print_header(f"USER {sid}")
    role = "Administrator" if int(user["IsAdmin"] or 0) == 1 else "Regular user"
    for label, value in (("Student ID", user["StudentId"]), ("Name", user["Name"]),
                         ("Role", role), ("Contact", user["tel"] or "-"),
                         ("Created", user["CreateTime"]), ("Updated", user["UpdateTime"])):
        print(f"  {label:<12}: {value}")
    pause()


def _update_user_flow():
    print_header("UPDATE USER")
    sid = ask_valid("Student ID to update", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, f"User '{sid}' was not found.")
        pause()
        return
    print("Press Enter to keep the current value.")
    name = ask_valid(f"New name [{user['Name']}]", validator.validate_name, optional=True)
    if name is None:
        return
    tel = ask_valid(f"New contact [{user['tel'] or '-'}]", validator.validate_tel, optional=True)
    if tel is None:
        return
    password = None
    if ask("Change password? (y/N): ").lower() in ("y", "yes"):
        password = ask_new_password()
        if password is None:
            return
    ok, msg = user_service.update_user(sid, name=name or None, tel=tel or None, password=password)
    show_result(ok, msg)
    pause()


def _delete_user_flow():
    print_header("DELETE USER")
    sid = ask_valid("Student ID to delete", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, f"User '{sid}' was not found.")
        pause()
        return
    if not confirm(f"Delete user '{user['Name']}' ({sid})? Their loan history and reservations will also be removed."):
        show_result(False, "Deletion cancelled.")
        pause()
        return
    ok, msg = user_service.delete_user(sid, current_actor())
    show_result(ok, msg)
    pause()


def _change_role_flow():
    print_header("CHANGE USER ROLE")
    sid = ask_valid("Student ID", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, f"User '{sid}' was not found.")
        pause()
        return
    current = "Administrator" if int(user["IsAdmin"] or 0) == 1 else "Regular user"
    print(f"  Current role: {current}")
    choice = ask("New role - 1) Administrator  2) Regular user: ")
    if choice not in ("1", "2"):
        show_result(False, "Invalid role selection.")
        pause()
        return
    ok, msg = user_service.set_user_role(sid, choice == "1", current_actor())
    show_result(ok, msg)
    pause()


def user_management_menu():
    items = [
        MenuItem("1", "l", "List all users", _list_users_flow),
        MenuItem("2", "a", "Add user", lambda: register_flow(prompt_admin=True)),
        MenuItem("3", "v", "View user details", _view_user_flow),
        MenuItem("4", "u", "Update user information", _update_user_flow),
        MenuItem("5", "d", "Delete user", _delete_user_flow),
        MenuItem("6", "r", "Change user role (permission)", _change_role_flow),
    ]
    return run_menu("USER MANAGEMENT", items, exit_label="Back")


# ---------------------------------------------------------------- statistics

def _show_summary():
    summary = stats_service.get_summary()
    if summary is None:
        show_result(False, "Statistics are unavailable right now.")
        pause()
        return
    print_header("SYSTEM OVERVIEW")
    labels = [("Total books (titles)", "total_books"),
              ("Total copies in stock", "total_copies"),
              ("Copies available", "available_copies"),
              ("Total users", "total_users"),
              ("Current loans", "active_loans"),
              ("Overdue loans", "overdue_loans"),
              ("Current reservations", "active_reservations")]
    for label, key in labels:
        print(f"  {label:<26}: {summary[key]}")
    pause()


def _show_low_stock():
    print_header(f"LOW-STOCK BOOKS (stock less than {BUSINESS_RULES['low_stock_threshold']})")
    rows = stats_service.get_low_stock_books()
    print_table(["Book ID", "Title", "Stock", "Available"],
                [[r["BookId"], r["BookName"], r["NumStorage"], r["NumCanBorrow"]] for r in rows])
    pause()


def _show_frequency():
    print_header("CIRCULATION FREQUENCY (most borrowed first)")
    rows = stats_service.get_circulation_frequency()
    print_table(["Rank", "Book ID", "Title", "Times borrowed"],
                [[i, r["BookId"], r["BookName"], r["times"]] for i, r in enumerate(rows, 1)])
    pause()


def _generate_charts_flow():
    print_header("STATISTICAL CHARTS")
    paths = stats_service.generate_charts()
    if not paths:
        print("  No charts were generated (no data, or matplotlib is unavailable).")
    else:
        print("  Charts saved:")
        for path in paths:
            print(f"    - {path}")
    pause()


def statistics_menu():
    items = [
        MenuItem("1", "o", "Overall summary", _show_summary),
        MenuItem("2", "l", "Low-stock books (stock < 3)", _show_low_stock),
        MenuItem("3", "f", "Circulation frequency ranking", _show_frequency),
        MenuItem("4", "g", "Generate statistical charts (PNG)", _generate_charts_flow),
    ]
    return run_menu("SYSTEM STATISTICS", items, exit_label="Back")


# ---------------------------------------------------------------- data tools

def _export_action(kind, fmt):
    path = ask("Output file path (Enter for default in data/export): ")
    if path == CANCEL_TOKEN:
        return
    path = path or None
    if kind == "users":
        ok, msg = data_io_service.export_users(fmt, path)
    else:
        ok, msg = data_io_service.export_books(fmt, path)
    show_result(ok, msg)
    pause()


def _import_action(kind):
    path = ask("Path to a JSON or CSV file [/ to cancel]: ")
    if not path or path == CANCEL_TOKEN:
        return
    if kind == "users":
        ok, msg = data_io_service.import_users(path)
    else:
        ok, msg = data_io_service.import_books(path)
    show_result(ok, msg)
    pause()


def _backup_now_action():
    path = backup_service.backup_database()
    show_result(path is not None, f"Backup created: {path}" if path else "Backup failed. See logs.")
    pause()


def _restore_action():
    backups = backup_service.list_backups()
    print_header("RESTORE DATABASE")
    if backups:
        for index, path in enumerate(backups, 1):
            print(f"  {index}. {os.path.basename(path)}")
    else:
        print("  No backups found in data/backup.")
    choice = ask("Enter a backup number, a file path, or / to cancel: ")
    if choice in ("", CANCEL_TOKEN):
        return
    if choice.isdigit() and 1 <= int(choice) <= len(backups):
        path = backups[int(choice) - 1]
    else:
        path = choice
    if not confirm("Restoring replaces the current database contents (a safety copy is made first)."):
        show_result(False, "Restore cancelled.")
        pause()
        return
    ok, msg = backup_service.restore_database(path)
    show_result(ok, msg)
    pause()


def _periodic_backup_action():
    if backup_service.is_periodic_running():
        show_result(True, "Periodic backup is already running.")
    else:
        started = backup_service.start_periodic_backup()
        show_result(started, "Periodic backup started." if started else "Could not start periodic backup.")
    pause()


def data_menu():
    items = [
        MenuItem("1", "c", "Export users to CSV", lambda: _export_action("users", "csv")),
        MenuItem("2", "j", "Export users to JSON", lambda: _export_action("users", "json")),
        MenuItem("3", "o", "Export books to JSON", lambda: _export_action("books", "json")),
        MenuItem("4", "v", "Export books to CSV", lambda: _export_action("books", "csv")),
        MenuItem("5", "m", "Import users (JSON/CSV)", lambda: _import_action("users")),
        MenuItem("6", "i", "Import books (JSON/CSV)", lambda: _import_action("books")),
        MenuItem("7", "k", "Back up database now", _backup_now_action),
        MenuItem("8", "e", "Restore database from backup", _restore_action),
        MenuItem("9", "p", "Start periodic backup", _periodic_backup_action),
    ]
    return run_menu("DATA IMPORT / EXPORT AND BACKUP", items, exit_label="Back")


# ---------------------------------------------------------------- main and admin menus

def admin_menu():
    if not auth_service.is_admin():
        show_result(False, "Administrator rights are required for this menu.")
        pause()
        return None
    items = [
        MenuItem("1", "u", "User management", user_management_menu),
        MenuItem("2", "b", "Book management", book_management_menu),
        MenuItem("3", "c", "Circulation management", circulation_management_menu),
        MenuItem("4", "s", "System statistics", statistics_menu),
        MenuItem("5", "d", "Data import/export and backup", data_menu),
        MenuItem("6", "r", "Regular user functions", user_functions_menu),
        MenuItem("7", "i", "System information", show_system_info),
    ]
    return run_menu(f"ADMINISTRATOR MENU - {auth_service.current_user['Name']}", items,
                    exit_label="Logout")


def main_menu():
    items = [
        MenuItem("1", "l", "Login", login_flow),
        MenuItem("2", "r", "Register new account", lambda: register_flow()),
        MenuItem("3", "i", "System information", show_system_info),
        MenuItem("4", "?", "Help", show_help_menu),
        MenuItem("5", "x", "Exit system", lambda: EXIT),
    ]
    while True:
        result = run_menu("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", items, exit_label="Exit system")
        if result == EXIT or result is None:
            if confirm("Exit the Library Management System?"):
                return
