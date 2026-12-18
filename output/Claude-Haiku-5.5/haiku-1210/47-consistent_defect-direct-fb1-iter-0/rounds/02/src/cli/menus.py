"""Multi-level menu definitions: main, user, administrator and help menus."""

from cli.actions import (
    add_book_action,
    add_user_action,
    backup_action,
    book_status_action,
    borrow_action,
    change_privilege_action,
    charts_action,
    delete_book_action,
    delete_user_action,
    export_books_action,
    export_users_action,
    frequency_action,
    import_books_action,
    import_users_action,
    list_active_loans_action,
    list_users_action,
    low_stock_action,
    my_history_action,
    overview_action,
    register_action,
    reserve_action,
    restore_action,
    return_action,
    search_books_action,
    update_book_action,
    update_user_action,
    view_user_action,
)
from cli.console import MenuItem, ask, print_header, print_message, pause, run_menu
from config.database_mode import db_mode_manager
from config.settings import APP_NAME, APP_VERSION, FILE_PATHS
from services.auth_service import auth_service
from services.data_service import data_service
from utils.database import db_manager
from utils.validators import validator


def _submenu(title, factory):
    """Wrap a submenu so that its 'back' result does not propagate to the parent menu."""
    def _run():
        run_menu(title, factory())
        return None
    return _run


def _logout_action():
    auth_service.logout()
    print_message(True, "You have been logged out.")
    return "back"


def login_action():
    print_header("USER LOGIN")
    student_id = ask("Student ID", validator.validate_student_id)
    password = ask("Password", secret=True)
    ok, message = auth_service.login(student_id, password)
    print_message(ok, message)
    if not ok:
        pause()
        return None
    if auth_service.is_admin():
        run_menu("ADMINISTRATOR MENU", admin_menu_items())
    else:
        run_menu("USER MENU", user_menu_items(logout=True))
    return None


def system_information():
    print_header("SYSTEM INFORMATION")
    print(f"Application     : {APP_NAME} v{APP_VERSION}")
    print(f"Database mode   : {db_mode_manager.current_mode}")
    print(f"Database file   : {db_manager.db_path}")
    connected = db_manager.test_connection()
    print(f"Connection      : {'CONNECTED' if connected else 'FAILED'}")
    print("Table structure:")
    for table, columns in db_manager.get_table_info().items():
        if not columns:
            print(f"  {table}: MISSING")
            continue
        described = ", ".join(f"{c['name']} ({c['type'] or 'TEXT'})" for c in columns)
        print(f"  {table}: {described}")
    print(f"Backups stored  : {len(data_service.list_backups())} in {FILE_PATHS['backup_dir']}")
    print(f"Operation log   : {FILE_PATHS['operation_log']}")
    print(f"System log      : {FILE_PATHS['system_log']}")
    if auth_service.is_logged_in():
        print(f"Logged in as    : {auth_service.current_student_id()}")
    else:
        print("Logged in as    : (not logged in)")
    return None


def help_items():
    return [
        MenuItem("1", "i", "Input format instructions", help_input_formats),
        MenuItem("2", "f", "Function descriptions", help_functions),
        MenuItem("3", "k", "Shortcut keys", help_shortcuts),
        MenuItem("0", "x", "Back", lambda: "back"),
    ]


def help_input_formats():
    print_header("INPUT FORMAT INSTRUCTIONS")
    print("Student ID : 1-20 letters or digits, no spaces or special characters.")
    print("Name       : 1-20 characters; Chinese or English letters, spaces, '.', ''' and '-'.")
    print("Password   : 6-40 characters (stored as an MD5 hash).")
    print("Contact    : optional; phone number (e.g. +86 13800000000) or email address.")
    print("Book ID    : 1-30 letters, digits or hyphens (ISBN style). Must be unique.")
    print("Title      : 1-30 characters.  Author: 1-20 characters.")
    print("Category   : optional, 1-10 characters.  Publisher: optional, 1-30 characters.")
    print("Date       : YYYY-MM-DD, e.g. 2024-02-29 (validated as a real calendar date).")
    print("Stock      : whole number, 0 or greater.")
    print("File paths: .json or .csv files, e.g. evaluation/test_users.json")
    print("Cancel     : type / at any prompt to cancel the current operation.")
    return None


def help_functions():
    print_header("FUNCTION DESCRIPTIONS")
    print("Login / Register : sign in, or create a regular user account.")
    print("Borrow           : borrow a book (max 5 for users, 10 for administrators;")
    print("                   at most 2 copies of the same book per user).")
    print("Return           : return a borrowed book; the reservation queue is notified.")
    print("Reserve          : join the queue for a book with no available copies.")
    print("Search           : search by title (fuzzy), author, category, book ID or publisher.")
    print("History          : view current loans (with overdue flags), reservations and returns.")
    print("Book status      : details, loans and reservation queue for one book.")
    print("User management  : administrators add, update, delete, list and promote users.")
    print("Book management  : administrators add, update, delete and search books.")
    print("Circulation mgmt : administrators borrow/return/reserve for any user, list loans.")
    print("Statistics       : overview, low stock (< 5 copies), frequency, PNG charts.")
    print("Data management  : backup/restore, JSON/CSV export and import.")
    return None


def help_shortcuts():
    print_header("SHORTCUT KEYS")
    print("Every menu item can be selected by its number or its letter shortcut.")
    print("Main menu        : l=login, r=register, i=info, h=help, q=exit")
    print("User menu        : b=borrow, r=return, v=reserve, s=search, c=history, k=book status,")
    print("                   h=help, o=logout")
    print("Admin menu       : u=users, b=books, c=circulation, s=statistics, d=data,")
    print("                   f=regular user functions, h=help, o=logout")
    print("Sub menus        : x=back. Type ? in any menu to list its shortcut keys.")
    return None


def user_menu_items(logout=True):
    last = (MenuItem("0", "o", "Logout", _logout_action) if logout
            else MenuItem("0", "x", "Back", lambda: "back"))
    return [
        MenuItem("1", "b", "Borrow a book", borrow_action),
        MenuItem("2", "r", "Return a book", return_action),
        MenuItem("3", "v", "Reserve an out-of-stock book", reserve_action),
        MenuItem("4", "s", "Search books", search_books_action),
        MenuItem("5", "c", "My circulation history", my_history_action),
        MenuItem("6", "k", "Book status", book_status_action),
        MenuItem("7", "h", "Help", _submenu("HELP", help_items), submenu=True),
        last,
    ]


def user_management_items():
    return [
        MenuItem("1", "a", "Add user", add_user_action),
        MenuItem("2", "e", "Update user", update_user_action),
        MenuItem("3", "d", "Delete user", delete_user_action),
        MenuItem("4", "l", "List all users", list_users_action),
        MenuItem("5", "v", "View user details", view_user_action),
        MenuItem("6", "p", "Change privilege level", change_privilege_action),
        MenuItem("0", "x", "Back", lambda: "back"),
    ]


def book_management_items():
    return [
        MenuItem("1", "a", "Add book", add_book_action),
        MenuItem("2", "e", "Update book", update_book_action),
        MenuItem("3", "d", "Delete book", delete_book_action),
        MenuItem("4", "s", "Search books", search_books_action),
        MenuItem("5", "k", "Book status", book_status_action),
        MenuItem("0", "x", "Back", lambda: "back"),
    ]


def circulation_management_items():
    return [
        MenuItem("1", "b", "Borrow for a user", borrow_action),
        MenuItem("2", "r", "Return for a user", return_action),
        MenuItem("3", "v", "Reserve for a user", reserve_action),
        MenuItem("4", "l", "List active loans (overdue flags)", list_active_loans_action),
        MenuItem("0", "x", "Back", lambda: "back"),
    ]


def statistics_items():
    return [
        MenuItem("1", "o", "System overview", overview_action),
        MenuItem("2", "l", "Insufficient stock list", low_stock_action),
        MenuItem("3", "f", "Circulation frequency", frequency_action),
        MenuItem("4", "c", "Generate statistical charts", charts_action),
        MenuItem("0", "x", "Back", lambda: "back"),
    ]


def data_management_items():
    return [
        MenuItem("1", "b", "Backup database", backup_action),
        MenuItem("2", "r", "Restore database from backup", restore_action),
        MenuItem("3", "u", "Export users (CSV default)", export_users_action),
        MenuItem("4", "k", "Export books (JSON default)", export_books_action),
        MenuItem("5", "i", "Import users (JSON/CSV)", import_users_action),
        MenuItem("6", "m", "Import books (JSON/CSV)", import_books_action),
        MenuItem("0", "x", "Back", lambda: "back"),
    ]


def admin_menu_items():
    return [
        MenuItem("1", "u", "User management", _submenu("USER MANAGEMENT", user_management_items), submenu=True),
        MenuItem("2", "b", "Book management", _submenu("BOOK MANAGEMENT", book_management_items), submenu=True),
        MenuItem("3", "c", "Circulation management", _submenu("CIRCULATION MANAGEMENT",
                                                             circulation_management_items), submenu=True),
        MenuItem("4", "s", "System statistics", _submenu("SYSTEM STATISTICS", statistics_items), submenu=True),
        MenuItem("5", "d", "Data management", _submenu("DATA MANAGEMENT", data_management_items), submenu=True),
        MenuItem("6", "f", "Regular user functions", _submenu("USER MENU",
                                                             lambda: user_menu_items(logout=False)), submenu=True),
        MenuItem("7", "h", "Help", _submenu("HELP", help_items), submenu=True),
        MenuItem("0", "o", "Logout", _logout_action),
    ]


def main_menu():
    """Top-level menu. Returns when the user exits the system."""
    items = [
        MenuItem("1", "l", "User login", login_action, submenu=True),
        MenuItem("2", "r", "Register new account", register_action),
        MenuItem("3", "i", "System information", system_information),
        MenuItem("4", "h", "Help", _submenu("HELP", help_items), submenu=True),
        MenuItem("0", "q", "Exit system", lambda: "exit", submenu=True),
    ]
    return run_menu("MAIN MENU", items)
