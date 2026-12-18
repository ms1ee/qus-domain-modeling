"""Menu screens and interactive actions for the Library Management System."""
import functools
import os

from config import settings
from config.database_mode import db_mode_manager
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_service import data_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui.console import (
    Menu,
    MenuItem,
    ask,
    confirm,
    pause,
    print_book_detail,
    print_book_table,
    print_loan_list,
    show_help,
)
from utils.database import TABLE_NAMES, DatabaseError, db_manager
from utils.validators import validator


# ----- permission guards ---------------------------------------------------
def _require_login(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_logged_in():
            print("Please log in first.")
            return None
        return func(*args, **kwargs)
    return wrapper


def _require_admin(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_admin():
            print("Permission denied: this function is for administrators only.")
            return None
        return func(*args, **kwargs)
    return wrapper


def _current_id():
    user = auth_service.current_user
    return user.student_id if user else ""


def _validate_role(value):
    if value in ("0", "1"):
        return True, ""
    return False, "Role must be 0 (regular user) or 1 (administrator)."


def _validate_stock(value):
    return validator.validate_non_negative_int(value, "Stock quantity")


# ----- system information -----------------------------------------------------
def print_database_status():
    print(f"Database mode : {db_mode_manager.current_mode or 'unknown'}")
    print(f"Database file : {db_manager.db_path}")
    status = "CONNECTED" if db_manager.test_connection() else "NOT AVAILABLE"
    print(f"Connection    : {status}")
    for table in TABLE_NAMES:
        try:
            columns = db_manager.describe_table(table)
        except DatabaseError as exc:
            print(f"  Table '{table}': unavailable ({exc})")
            continue
        print(f"  Table '{table}' ({len(columns)} columns):")
        for column in columns:
            pk = " PK" if column["pk"] else ""
            print(f"     - {column['name']:<14} {(column['type'] or ''):<14}{pk}")


def show_system_info():
    print(f"\n{'=' * 70}\nSYSTEM INFORMATION\n{'=' * 70}")
    print("Library Management System, version 1.0")
    print(f"Log file      : {os.path.join(settings.FILE_PATHS['log_dir'], 'system.log')}")
    print(f"Backups       : {settings.FILE_PATHS['backup_dir']}")
    print(f"Charts        : {settings.FILE_PATHS['charts_dir']}")
    print_database_status()
    summary = stats_service.get_summary()
    print(f"Books: {summary['books']}   Users: {summary['users']}   "
          f"Active loans: {summary['active_loans']}   Reservations: {summary['reservations']}")
    pause()


# ----- account registration ------------------------------------------------
def register_account():
    print("\n--- New account registration ---")
    student_id = ask("Student ID (letters and digits)", validator.validate_student_id)
    if student_id is None:
        return None
    name = ask("Name", validator.validate_name)
    if name is None:
        return None
    password = ask("Password", validator.validate_password, secret=True)
    if password is None:
        return None
    confirm_pwd = ask("Confirm password", secret=True)
    if confirm_pwd is None:
        return None
    if confirm_pwd != password:
        print("Passwords do not match. Registration cancelled.")
        pause()
        return None
    tel = ask("Contact (phone or e-mail)", validator.validate_contact, optional=True)
    if tel is None:
        return None
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    print(message)
    pause()
    return None


def _login():
    student_id = ask("Student ID", validator.validate_student_id)
    if student_id is None:
        return None
    password = ask("Password", validator.validate_password, secret=True)
    if password is None:
        return None
    ok, message = auth_service.login(student_id, password)
    print(message)
    if not ok:
        pause()
        return None
    try:
        if auth_service.is_admin():
            run_admin_menu()
        else:
            run_user_menu()
    finally:
        auth_service.logout()
    print("You have been logged out.")
    return None


# ----- regular user functions ----------------------------------------------
@_require_login
def borrow_action():
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return None
    ok, message = borrow_service.borrow_book(_current_id(), book_id)
    print(message)
    pause()
    return None


@_require_login
def return_action():
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return None
    ok, message = borrow_service.return_book(_current_id(), book_id)
    print(message)
    pause()
    return None


@_require_login
def reserve_action():
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return None
    ok, message = borrow_service.reserve_book(_current_id(), book_id)
    print(message)
    pause()
    return None


@_require_login
def cancel_reservation_action():
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return None
    ok, message = borrow_service.cancel_reservation(_current_id(), book_id)
    print(message)
    pause()
    return None


@_require_login
def my_history_action():
    history = borrow_service.get_user_history(_current_id())
    print_loan_list("CURRENTLY BORROWED", history["borrowed"])
    print_loan_list("RESERVATIONS", history["reserved"])
    print_loan_list("RETURNED (PAST RECORDS)", history["returned"])
    pause()
    return None


@_require_login
def search_books_action():
    print("Enter one or more criteria. Press Enter to skip a field.")
    title = ask("Title keyword (fuzzy match)", optional=True)
    if title is None:
        return None
    author = ask("Author (exact match)", validator.validate_author, optional=True)
    if author is None:
        return None
    category = ask("Category (exact match)", validator.validate_category, optional=True)
    if category is None:
        return None
    book_id = ask("Book ID (exact match)", validator.validate_book_id, optional=True)
    if book_id is None:
        return None
    publisher = ask("Publisher (exact match)", validator.validate_publisher, optional=True)
    if publisher is None:
        return None
    if not any([title, author, category, book_id, publisher]):
        print("Please enter at least one search criterion.")
        pause()
        return None
    books = book_service.search_books(
        title=title or None, author=author or None, category=category or None,
        book_id=book_id or None, publisher=publisher or None)
    print_book_table(books)
    pause()
    return None


@_require_login
def book_status_action():
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return None
    status = book_service.get_book_status(book_id)
    if status["book"] is None:
        print("Book not found.")
        pause()
        return None
    print_book_detail(status["book"])
    print_loan_list("ACTIVE LOANS", status["loans"])
    print_loan_list("RESERVATION QUEUE", status["reservations"])
    pause()
    return None


def _user_items():
    return [
        MenuItem("1", "b", "Borrow a book", borrow_action),
        MenuItem("2", "r", "Return a book", return_action),
        MenuItem("3", "v", "Reserve an out-of-stock book", reserve_action),
        MenuItem("4", "c", "Cancel a reservation", cancel_reservation_action),
        MenuItem("5", "q", "My borrowing history", my_history_action),
        MenuItem("6", "s", "Search books", search_books_action),
        MenuItem("7", "t", "Book status query", book_status_action),
    ]


def run_user_menu():
    """Regular user session menu (or administrator session with logout)."""
    items = _user_items() + [MenuItem("8", "o", "Logout", lambda: True)]
    Menu("USER MENU", items, allow_back=False).run()


def run_user_functions():
    """Regular user functions opened from the administrator menu."""
    Menu("REGULAR USER FUNCTIONS", _user_items(), allow_back=True).run()


# ----- user management ------------------------------------------------------
@_require_admin
def list_users_action():
    users = user_service.get_all_users()
    header = f"{'Student ID':<14}{'Name':<22}{'Role':<16}{'Contact':<24}{'Created':<20}"
    print(header)
    print("-" * len(header))
    for user in users:
        print(f"{user.student_id:<14}{user.name:<22}{user.role_name:<16}"
              f"{(user.tel or '-'):<24}{(user.create_time or '-'):<20}")
    print(f"Total: {len(users)} user(s)")
    pause()
    return None


@_require_admin
def view_user_action():
    student_id = ask("Student ID", validator.validate_student_id)
    if student_id is None:
        return None
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("User not found.")
    else:
        print(f"  Student ID : {user.student_id}\n  Name       : {user.name}\n"
              f"  Role       : {user.role_name}\n  Contact    : {user.tel or '-'}\n"
              f"  Created    : {user.create_time or '-'}\n  Updated    : {user.update_time or '-'}")
    pause()
    return None


@_require_admin
def edit_user_action():
    student_id = ask("Student ID of the user to edit", validator.validate_student_id)
    if student_id is None:
        return None
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("User not found.")
        pause()
        return None
    print("Press Enter to keep the current value.")
    name = ask(f"New name (current: {user.name})", validator.validate_name, optional=True)
    if name is None:
        return None
    password = ask("New password", validator.validate_password, optional=True, secret=True)
    if password is None:
        return None
    tel = ask(f"New contact (current: {user.tel or '-'})", validator.validate_contact, optional=True)
    if tel is None:
        return None
    ok, message = user_service.update_user(student_id, name=name or None,
                                           password=password or None, tel=tel or None)
    print(message)
    pause()
    return None


@_require_admin
def delete_user_action():
    student_id = ask("Student ID of the user to delete", validator.validate_student_id)
    if student_id is None:
        return None
    current = auth_service.current_user
    if current is not None and current.student_id == student_id:
        print("You cannot delete the account you are logged in with.")
        pause()
        return None
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("User not found.")
        pause()
        return None
    if not confirm(f"Delete user '{user.name}' ({student_id}) and all of their records?"):
        print("Deletion cancelled.")
        pause()
        return None
    ok, message = user_service.delete_user(student_id)
    print(message)
    pause()
    return None


@_require_admin
def change_role_action():
    student_id = ask("Student ID of the user", validator.validate_student_id)
    if student_id is None:
        return None
    role = ask("New role: 1 = administrator, 0 = regular user", _validate_role)
    if role is None:
        return None
    make_admin = role == "1"
    current = auth_service.current_user
    if current is not None and current.student_id == student_id and not make_admin:
        print("You cannot remove your own administrator rights while logged in.")
        pause()
        return None
    ok, message = user_service.set_user_role(student_id, make_admin)
    print(message)
    pause()
    return None


@_require_admin
def run_user_management():
    Menu("USER MANAGEMENT", [
        MenuItem("1", "n", "Register a new user", register_account),
        MenuItem("2", "l", "List all users", list_users_action),
        MenuItem("3", "v", "View user details", view_user_action),
        MenuItem("4", "e", "Edit user information", edit_user_action),
        MenuItem("5", "d", "Delete a user", delete_user_action),
        MenuItem("6", "r", "Change user role (permissions)", change_role_action),
    ]).run()
    return None


# ----- book management ------------------------------------------------------
@_require_admin
def add_book_action():
    print("\n--- Add a new book ---")
    title = ask("Book title", validator.validate_book_title)
    if title is None:
        return None
    book_id = ask("Book ID (ISBN recommended)", validator.validate_book_id)
    if book_id is None:
        return None
    author = ask("Author", validator.validate_author)
    if author is None:
        return None
    category = ask("Category", validator.validate_category, optional=True)
    if category is None:
        return None
    publisher = ask("Publisher", validator.validate_publisher, optional=True)
    if publisher is None:
        return None
    publish_time = ask("Publication date (YYYY-MM-DD)", validator.validate_optional_date, optional=True)
    if publish_time is None:
        return None
    stock = ask("Stock quantity", _validate_stock, optional=True)
    if stock is None:
        return None
    ok, message = book_service.add_book(
        title, book_id, author, category or None, publisher or None,
        publish_time or None, int(stock) if stock else 0)
    print(message)
    pause()
    return None


@_require_admin
def list_books_action():
    print_book_table(book_service.get_all_books())
    pause()
    return None


@_require_admin
def update_book_action():
    book_id = ask("Book ID to update", validator.validate_book_id)
    if book_id is None:
        return None
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("Book not found.")
        pause()
        return None
    print_book_detail(book)
    print("Press Enter to keep the current value.")
    title = ask(f"New title (current: {book.book_name})", validator.validate_book_title, optional=True)
    if title is None:
        return None
    author = ask(f"New author (current: {book.auth})", validator.validate_author, optional=True)
    if author is None:
        return None
    category = ask(f"New category (current: {book.category or '-'})", validator.validate_category, optional=True)
    if category is None:
        return None
    publisher = ask(f"New publisher (current: {book.publisher or '-'})", validator.validate_publisher, optional=True)
    if publisher is None:
        return None
    publish_time = ask(f"New publication date (current: {book.publish_time or '-'})",
                       validator.validate_optional_date, optional=True)
    if publish_time is None:
        return None
    stock = ask(f"New stock quantity (current: {book.num_storage})", _validate_stock, optional=True)
    if stock is None:
        return None
    ok, message = book_service.update_book(
        book_id, book_name=title or None, auth=author or None, category=category or None,
        publisher=publisher or None, publish_time=publish_time or None, num_storage=stock or None)
    print(message)
    pause()
    return None


@_require_admin
def delete_book_action():
    book_id = ask("Book ID to delete", validator.validate_book_id)
    if book_id is None:
        return None
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("Book not found.")
        pause()
        return None
    print_book_detail(book)
    if not confirm(f"Permanently delete '{book.book_name}' ({book_id})?"):
        print("Deletion cancelled.")
        pause()
        return None
    ok, message = book_service.delete_book(book_id)
    print(message)
    pause()
    return None


@_require_admin
def import_books_action():
    path = ask("Path to a JSON or CSV file")
    if path is None:
        return None
    ok, message = data_service.import_books(path)
    print(message)
    pause()
    return None


@_require_admin
def export_books_action():
    default = os.path.join(settings.FILE_PATHS["export_dir"], "books_export.json")
    path = ask("Output path ending in .json or .csv (Enter for default)", optional=True)
    if path is None:
        return None
    ok, message = data_service.export_books(path or default)
    print(message)
    pause()
    return None


@_require_admin
def run_book_management():
    Menu("BOOK MANAGEMENT", [
        MenuItem("1", "a", "Add a book", add_book_action),
        MenuItem("2", "l", "List all books", list_books_action),
        MenuItem("3", "s", "Search books", search_books_action),
        MenuItem("4", "u", "Update book information", update_book_action),
        MenuItem("5", "d", "Delete a book", delete_book_action),
        MenuItem("6", "t", "Book status query", book_status_action),
        MenuItem("7", "i", "Import books (JSON/CSV)", import_books_action),
        MenuItem("8", "x", "Export books (JSON/CSV)", export_books_action),
    ]).run()
    return None


# ----- circulation management -----------------------------------------------
@_require_admin
def list_active_loans_action():
    print_loan_list("ACTIVE LOANS", borrow_service.get_all_active_loans())
    pause()
    return None


@_require_admin
def show_queue_action():
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return None
    print_loan_list("RESERVATION QUEUE", borrow_service.get_reservation_queue(book_id))
    pause()
    return None


@_require_admin
def admin_borrow_action():
    student_id = ask("Student ID of the borrower", validator.validate_student_id)
    if student_id is None:
        return None
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return None
    ok, message = borrow_service.borrow_book(student_id, book_id)
    print(message)
    pause()
    return None


@_require_admin
def admin_return_action():
    student_id = ask("Student ID of the borrower", validator.validate_student_id)
    if student_id is None:
        return None
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return None
    ok, message = borrow_service.return_book(student_id, book_id)
    print(message)
    pause()
    return None


@_require_admin
def run_circulation_management():
    Menu("CIRCULATION MANAGEMENT", [
        MenuItem("1", "l", "List all active loans", list_active_loans_action),
        MenuItem("2", "q", "Show reservation queue for a book", show_queue_action),
        MenuItem("3", "b", "Borrow a book for a user", admin_borrow_action),
        MenuItem("4", "r", "Return a book for a user", admin_return_action),
    ]).run()
    return None


# ----- statistics -------------------------------------------------------------
@_require_admin
def summary_action():
    summary = stats_service.get_summary()
    print(f"\n  Total books          : {summary['books']}")
    print(f"  Total users          : {summary['users']}")
    print(f"  Current loans        : {summary['active_loans']}")
    print(f"  Current reservations : {summary['reservations']}")
    pause()
    return None


@_require_admin
def low_stock_action():
    books = stats_service.get_low_stock_books()
    print(f"\nBooks with stock below {settings.LOW_STOCK_THRESHOLD}:")
    if not books:
        print("  (none)")
    for book in books:
        print(f"  {book.book_name} (ID: {book.book_id}) - current stock: {book.num_storage}")
    pause()
    return None


@_require_admin
def frequency_action():
    rows = stats_service.get_circulation_frequency()
    print(f"\n{'Book ID':<16}{'Title':<34}{'Times':>8}")
    print("-" * 58)
    for row in rows:
        print(f"{row['BookId']:<16}{row['BookName'][:32]:<34}{row['Times']:>8}")
    pause()
    return None


@_require_admin
def charts_action():
    paths = stats_service.generate_charts()
    if not paths:
        print("No chart could be generated (not enough data, or a write error occurred; see logs).")
    for path in paths:
        print(f"Chart saved: {path}")
    pause()
    return None


@_require_admin
def run_statistics():
    Menu("SYSTEM STATISTICS", [
        MenuItem("1", "s", "Summary (totals and loans)", summary_action),
        MenuItem("2", "w", "Low-stock books", low_stock_action),
        MenuItem("3", "f", "Circulation frequency ranking", frequency_action),
        MenuItem("4", "c", "Generate statistical charts (PNG)", charts_action),
    ]).run()
    return None


# ----- data and backup -------------------------------------------------------
@_require_admin
def export_users_action():
    default = os.path.join(settings.FILE_PATHS["export_dir"], "users_export.csv")
    path = ask("Output CSV path (Enter for default)", optional=True)
    if path is None:
        return None
    ok, message = data_service.export_users_csv(path or default)
    print(message)
    pause()
    return None


@_require_admin
def import_users_action():
    path = ask("Path to a user file (.json or .csv)")
    if path is None:
        return None
    ok, message = data_service.import_users(path)
    print(message)
    pause()
    return None


@_require_admin
def backup_now_action():
    ok, message = data_service.backup_database()
    print(message)
    pause()
    return None


@_require_admin
def restore_action():
    backups = data_service.list_backups()
    if backups:
        print("Available backups (newest first):")
        for index, path in enumerate(backups, start=1):
            print(f"  [{index}] {path}")
    else:
        print("No backups found in the backup folder.")
    path = ask("Backup file path (or the number from the list above)")
    if path is None:
        return None
    if path.isdigit() and backups and 1 <= int(path) <= len(backups):
        path = backups[int(path) - 1]
    if not confirm("This will overwrite the current library database. Continue?"):
        print("Restore cancelled.")
        pause()
        return None
    ok, message = data_service.restore_database(path)
    print(message)
    pause()
    return None


@_require_admin
def run_data_management():
    Menu("DATA IMPORT / EXPORT AND BACKUP", [
        MenuItem("1", "e", "Export users (CSV)", export_users_action),
        MenuItem("2", "i", "Import users (JSON/CSV)", import_users_action),
        MenuItem("3", "b", "Back up database now", backup_now_action),
        MenuItem("4", "r", "Restore database from backup", restore_action),
    ]).run()
    return None


# ----- top-level menus -------------------------------------------------------
@_require_admin
def run_admin_menu():
    Menu("ADMINISTRATOR MENU", [
        MenuItem("1", "u", "User management", run_user_management),
        MenuItem("2", "k", "Book management", run_book_management),
        MenuItem("3", "c", "Circulation management", run_circulation_management),
        MenuItem("4", "s", "System statistics", run_statistics),
        MenuItem("5", "d", "Data import/export and backup", run_data_management),
        MenuItem("6", "f", "Regular user functions", run_user_functions),
        MenuItem("7", "o", "Logout", lambda: True),
    ], allow_back=False).run()
    return None


def run_main_menu():
    Menu("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", [
        MenuItem("1", "l", "Login", _login),
        MenuItem("2", "r", "Register a new account", register_account),
        MenuItem("3", "i", "System information", show_system_info),
        MenuItem("4", "h", "Help", show_help),
        MenuItem("5", "x", "Exit system", lambda: True),
    ], allow_back=False).run()
