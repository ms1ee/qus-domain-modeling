"""Multi-level command-line menus for guests, regular users and administrators."""
from collections import namedtuple

from config.settings import (APP_NAME, APP_VERSION, AUTO_BACKUP_INTERVAL_HOURS, BORROW_LIMIT_ADMIN,
                             BORROW_LIMIT_USER, FILE_PATHS, LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD,
                             MAX_COPIES_PER_USER)
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_service import data_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import db_manager
from utils.errors import DatabaseError
from utils.logger import log_error
from utils.validators import validator
from ui.console import confirm, print_table, prompt, prompt_field, show_result

MenuOption = namedtuple("MenuOption", "key shortcut label handler")
Field = namedtuple("Field", "key label validate optional secret")
Field.__new__.__defaults__ = (False, False)

EXIT_VALUES = ("logout", "exit")

BOOK_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"), ("Category", "Category"),
    ("Publisher", "Publisher"), ("NumStorage", "Stock"), ("NumCanBorrow", "Available"),
    ("NumBookinged", "Reserved"),
]


# ----------------------------------------------------------------------------
# Generic menu runner
# ----------------------------------------------------------------------------
def run_menu(title, options, can_back=True):
    """Show a menu until an option returns 'logout'/'exit' (propagated) or the user goes back."""
    while True:
        print()
        print("=" * 64)
        print(f" {title}")
        print("=" * 64)
        for opt in options:
            print(f"  {opt.key:>2}. {opt.label:<36} (shortcut: {opt.shortcut})")
        if can_back:
            print("   b. Back                                  (shortcut: b)")
        print("   ?. Help                                  (shortcut: ?)")
        choice = prompt("Select an option: ").lower()
        if choice == "?":
            help_menu()
            continue
        if can_back and choice == "b":
            return "back"
        selected = next((opt for opt in options if choice in (opt.key, opt.shortcut)), None)
        if selected is None:
            print("Invalid option. Enter a number or shortcut key (or '?' for help).")
            continue
        try:
            result = selected.handler()
        except DatabaseError as exc:
            print(f"[ERROR] {exc}")
        except Exception as exc:  # keep the program running on unexpected errors
            log_error("MENU", f"{title} / {selected.label}: {exc!r}")
            print("[ERROR] An unexpected error occurred. The details have been logged.")
        else:
            if result in EXIT_VALUES:
                return result


def _collect(spec):
    """Prompt for several fields. Returns a dict of values, or None if the user cancels."""
    values = {}
    for field in spec:
        raw = prompt_field(field.label, field.validate, optional=field.optional, secret=field.secret)
        if raw is None:
            print("Cancelled.")
            return None
        values[field.key] = raw
    return values


def _show_fields(record, fields):
    for label, key in fields:
        value = record.get(key)
        print(f"  {label:<16}: {'-' if value in (None, '') else value}")


def current_student_id():
    return auth_service.current_user["StudentId"]


def logout_action():
    auth_service.logout()
    print("You have been logged out.")
    return "logout"


# ----------------------------------------------------------------------------
# Main menu and authentication
# ----------------------------------------------------------------------------
def main_menu():
    options = [
        MenuOption("1", "l", "Login", login_flow),
        MenuOption("2", "r", "Register a new account", register_flow),
        MenuOption("3", "s", "Search books", book_search_flow),
        MenuOption("4", "i", "System information", system_info),
        MenuOption("5", "h", "Help", help_menu),
        MenuOption("0", "q", "Exit system", lambda: "exit"),
    ]
    return run_menu("Library Management System - Main Menu", options, can_back=False)


def login_flow():
    student_id = prompt_field("Student ID (b to go back)", validator.validate_student_id)
    if student_id is None:
        return None
    password = prompt_field("Password", validator.validate_password, secret=True)
    ok, message = auth_service.login(student_id, password)
    print(f"\n{message}")
    if not ok:
        return None
    result = dashboard()
    return "exit" if result == "exit" else None


def register_flow():
    values = _collect([
        Field("sid", "Student ID", validator.validate_student_id),
        Field("name", "Name", validator.validate_name),
        Field("password", "Password (6-40 characters)", validator.validate_password, secret=True),
        Field("tel", "Contact (phone/e-mail, optional)", validator.validate_tel, optional=True),
    ])
    if values is None:
        return None
    ok, message = user_service.register_user(values["sid"], values["name"], values["password"],
                                             values["tel"] or None)
    show_result(ok, message)
    return None


def dashboard():
    if auth_service.current_user is None:
        return "logout"
    if auth_service.is_admin():
        return admin_menu()
    return user_menu(can_back=False)


# ----------------------------------------------------------------------------
# Regular user menu
# ----------------------------------------------------------------------------
def user_menu(can_back=False):
    options = [
        MenuOption("1", "o", "Borrow a book", lambda: book_action(current_student_id(), borrow_service.borrow_book)),
        MenuOption("2", "r", "Return a book", lambda: book_action(current_student_id(), borrow_service.return_book)),
        MenuOption("3", "v", "Reserve a book (join queue)",
                   lambda: book_action(current_student_id(), borrow_service.reserve_book)),
        MenuOption("4", "x", "Cancel a reservation",
                   lambda: book_action(current_student_id(), borrow_service.cancel_reservation)),
        MenuOption("5", "f", "Search books", book_search_flow),
        MenuOption("6", "m", "My circulation history", lambda: history_flow(current_student_id())),
        MenuOption("7", "t", "Book status", book_status_flow),
        MenuOption("8", "p", "My profile", profile_flow),
        MenuOption("9", "l", "Log out", logout_action),
    ]
    title = f"Regular User Menu - {auth_service.current_user['Name']}"
    return run_menu(title, options, can_back=can_back)


def book_action(student_id, action):
    book_id = prompt_field("Book ID (b to cancel)", validator.validate_book_id)
    if book_id is None:
        print("Cancelled.")
        return
    ok, message = action(student_id, book_id)
    show_result(ok, message)


def history_flow(student_id):
    data = borrow_service.get_user_history(student_id)
    print("\n-- Currently borrowed --")
    print_table(data["current"], [("BookId", "Book ID"), ("BookName", "Title"),
                                  ("BorrowTime", "Borrowed"), ("DueDate", "Due date"),
                                  ("Overdue", "Overdue")])
    print("\n-- Reservations --")
    print_table(data["reservations"], [("BookId", "Book ID"), ("BookName", "Title"),
                                       ("BookingState", "Queue no.")])
    print("\n-- Past records (returned) --")
    print_table(data["past"], [("BookId", "Book ID"), ("BookName", "Title"),
                               ("BorrowTime", "Borrowed"), ("ReturnTime", "Returned")])


def profile_flow():
    user = auth_service.refresh_current_user()
    if user is None:
        return "logout"
    sid = user["StudentId"]
    role = "Administrator" if user["IsAdmin"] else "Regular user"
    print(f"\n  Student ID : {sid}\n  Name       : {user['Name']}\n"
          f"  Contact    : {user['tel'] or '-'}\n  Role       : {role}")
    values = _collect([
        Field("name", "New name (blank to keep)", validator.validate_name, optional=True),
        Field("password", "New password (blank to keep)", validator.validate_password, optional=True, secret=True),
        Field("tel", "New contact (blank to keep)", validator.validate_tel, optional=True),
    ])
    if values is None:
        return None
    ok, message = user_service.update_user(sid, name=values["name"], password=values["password"],
                                           tel=values["tel"])
    show_result(ok, message)
    auth_service.refresh_current_user()
    return None


# ----------------------------------------------------------------------------
# Administrator menu
# ----------------------------------------------------------------------------
def admin_menu():
    options = [
        MenuOption("1", "u", "User management", user_management_menu),
        MenuOption("2", "k", "Book management", book_management_menu),
        MenuOption("3", "c", "Circulation management", circulation_menu),
        MenuOption("4", "s", "System statistics", stats_menu),
        MenuOption("5", "d", "Data import/export and backup", data_menu),
        MenuOption("6", "p", "Regular user functions", lambda: user_menu(can_back=True)),
        MenuOption("7", "l", "Log out", logout_action),
        MenuOption("8", "e", "Exit system", lambda: "exit"),
    ]
    title = f"Administrator Menu - {auth_service.current_user['Name']}"
    return run_menu(title, options, can_back=False)


def user_management_menu():
    options = [
        MenuOption("1", "a", "Add user account", add_user_flow),
        MenuOption("2", "l", "List all users", list_users_flow),
        MenuOption("3", "i", "View user details", view_user_flow),
        MenuOption("4", "u", "Update user information", update_user_flow),
        MenuOption("5", "x", "Delete user account", delete_user_flow),
        MenuOption("6", "r", "Change privilege level", change_role_flow),
    ]
    return run_menu("User Management", options)


def ask_student_id(label="Student ID (b to cancel)"):
    return prompt_field(label, validator.validate_student_id)


def add_user_flow():
    values = _collect([
        Field("sid", "Student ID", validator.validate_student_id),
        Field("name", "Name", validator.validate_name),
        Field("password", "Password (6-40 characters)", validator.validate_password, secret=True),
        Field("tel", "Contact (phone/e-mail, optional)", validator.validate_tel, optional=True),
    ])
    if values is None:
        return None
    is_admin = confirm("Grant administrator privileges to this account?")
    ok, message = user_service.create_user(values["sid"], values["name"], values["password"],
                                           values["tel"] or None, is_admin=1 if is_admin else 0)
    show_result(ok, message)
    return None


def list_users_flow():
    users = user_service.get_all_users()
    rows = [{**user, "Role": "Administrator" if user["IsAdmin"] else "User"} for user in users]
    print_table(rows, [("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
                       ("tel", "Contact"), ("CreateTime", "Created")])
    return None


def view_user_flow():
    sid = ask_student_id()
    if sid is None:
        return None
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, f"User '{sid}' not found.")
        return None
    _show_fields(user, [("Student ID", "StudentId"), ("Name", "Name"), ("Contact", "tel"),
                        ("Created", "CreateTime"), ("Updated", "UpdateTime")])
    print(f"  {'Role':<16}: {'Administrator' if user['IsAdmin'] else 'Regular user'}")
    return None


def update_user_flow():
    sid = ask_student_id()
    if sid is None:
        return None
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, f"User '{sid}' not found.")
        return None
    print(f"  Current name: {user['Name']}   contact: {user['tel'] or '-'}")
    values = _collect([
        Field("name", "New name (blank to keep)", validator.validate_name, optional=True),
        Field("password", "New password (blank to keep)", validator.validate_password, optional=True, secret=True),
        Field("tel", "New contact (blank to keep)", validator.validate_tel, optional=True),
    ])
    if values is None:
        return None
    ok, message = user_service.update_user(sid, name=values["name"], password=values["password"],
                                           tel=values["tel"])
    show_result(ok, message)
    if ok and sid == current_student_id():
        auth_service.refresh_current_user()
    return None


def delete_user_flow():
    sid = ask_student_id()
    if sid is None:
        return None
    if sid == current_student_id():
        show_result(False, "You cannot delete the account you are logged into.")
        return None
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, f"User '{sid}' not found.")
        return None
    if not confirm(f"Delete user {sid} ({user['Name']})? All of this user's history will be removed"):
        print("Deletion cancelled.")
        return None
    ok, message = user_service.delete_user(sid)
    show_result(ok, message)
    return None


def change_role_flow():
    sid = ask_student_id()
    if sid is None:
        return None
    if sid == current_student_id():
        show_result(False, "You cannot change the privilege level of your own account.")
        return None
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, f"User '{sid}' not found.")
        return None
    current = "Administrator" if user["IsAdmin"] else "Regular user"
    print(f"  Current privilege level: {current}")
    make_admin = confirm(f"Set {sid} as an administrator? (answer 'no' to make a regular user)")
    ok, message = user_service.set_user_role(sid, make_admin)
    show_result(ok, message)
    return None


def book_management_menu():
    options = [
        MenuOption("1", "a", "Add book", add_book_flow),
        MenuOption("2", "u", "Update book information", update_book_flow),
        MenuOption("3", "x", "Delete book", delete_book_flow),
        MenuOption("4", "f", "Search books", book_search_flow),
        MenuOption("5", "i", "Book details and status", book_status_flow),
        MenuOption("6", "l", "List all books", list_books_flow),
    ]
    return run_menu("Book Management", options)


def add_book_flow():
    values = _collect([
        Field("title", "Book title", validator.validate_book_name),
        Field("bid", "Book ID (e.g. ISBN)", validator.validate_book_id),
        Field("author", "Author", validator.validate_author),
        Field("category", "Category (optional)", validator.validate_category, optional=True),
        Field("publisher", "Publisher (optional)", validator.validate_publisher, optional=True),
        Field("publish_time", "Publication date YYYY-MM-DD (optional)", validator.validate_optional_date,
              optional=True),
        Field("stock", "Stock quantity (non-negative integer)", validator.validate_non_negative_int),
    ])
    if values is None:
        return None
    ok, message = book_service.add_book(
        book_name=values["title"], book_id=values["bid"], auth=values["author"],
        category=values["category"] or None, publisher=values["publisher"] or None,
        publish_time=values["publish_time"] or None, num_storage=values["stock"])
    show_result(ok, message)
    return None


def update_book_flow():
    bid = prompt_field("Book ID to update (b to cancel)", validator.validate_book_id)
    if bid is None:
        return None
    book = book_service.get_book_by_id(bid)
    if book is None:
        show_result(False, f"Book ID '{bid}' does not exist.")
        return None
    _show_fields(book, [("Title", "BookName"), ("Author", "Auth"), ("Category", "Category"),
                        ("Publisher", "Publisher"), ("Publish date", "PublishTime"),
                        ("Total stock", "NumStorage"), ("Available", "NumCanBorrow")])
    values = _collect([
        Field("title", "New title (blank to keep)", validator.validate_book_name, optional=True),
        Field("author", "New author (blank to keep)", validator.validate_author, optional=True),
        Field("category", "New category (blank to keep)", validator.validate_category, optional=True),
        Field("publisher", "New publisher (blank to keep)", validator.validate_publisher, optional=True),
        Field("publish_time", "New publication date (blank to keep)", validator.validate_optional_date,
              optional=True),
        Field("stock", "New total stock (blank to keep)", validator.validate_non_negative_int, optional=True),
    ])
    if values is None:
        return None
    ok, message = book_service.update_book(
        bid, book_name=values["title"], auth=values["author"], category=values["category"],
        publisher=values["publisher"], publish_time=values["publish_time"], num_storage=values["stock"])
    show_result(ok, message)
    return None


def delete_book_flow():
    bid = prompt_field("Book ID to delete (b to cancel)", validator.validate_book_id)
    if bid is None:
        return None
    book = book_service.get_book_by_id(bid)
    if book is None:
        show_result(False, f"Book ID '{bid}' does not exist.")
        return None
    print(f"  Title: {book['BookName']}   Author: {book['Auth']}   Stock: {book['NumStorage']}")
    if not confirm(f"Permanently delete book {bid} ({book['BookName']})?"):
        print("Deletion cancelled.")
        return None
    ok, message = book_service.delete_book(bid)
    show_result(ok, message)
    return None


def list_books_flow():
    print_table(book_service.get_all_books(), BOOK_COLUMNS)
    return None


def book_search_flow():
    print("Search by any combination of conditions. Leave a field blank to skip it.")
    values = _collect([
        Field("title", "Title keyword (partial match)", validator.validate_search_text, optional=True),
        Field("author", "Author (exact)", validator.validate_search_text, optional=True),
        Field("category", "Category (exact)", validator.validate_search_text, optional=True),
        Field("book_id", "Book ID (exact)", validator.validate_search_text, optional=True),
        Field("publisher", "Publisher (exact)", validator.validate_search_text, optional=True),
    ])
    if values is None:
        return None
    if not any(values.values()):
        show_result(False, "Please enter at least one search condition.")
        return None
    rows = book_service.search_books(title=values["title"], author=values["author"],
                                     category=values["category"], book_id=values["book_id"],
                                     publisher=values["publisher"])
    print(f"\n{len(rows)} book(s) found.")
    print_table(rows, BOOK_COLUMNS)
    return None


def book_status_flow():
    bid = prompt_field("Book ID (b to cancel)", validator.validate_book_id)
    if bid is None:
        return None
    status = book_service.get_book_status(bid)
    if status is None:
        show_result(False, f"Book ID '{bid}' does not exist.")
        return None
    book = status["book"]
    _show_fields(book, [("Title", "BookName"), ("Book ID", "BookId"), ("Author", "Auth"),
                        ("Category", "Category"), ("Publisher", "Publisher"),
                        ("Publish date", "PublishTime"), ("Total stock", "NumStorage"),
                        ("Available", "NumCanBorrow"), ("Reserved", "NumBookinged")])
    print("\n-- Current loans --")
    print_table(status["loans"], [("StudentId", "Student ID"), ("Name", "Name"),
                                  ("BorrowTime", "Borrowed"), ("DueDate", "Due date")])
    print("\n-- Reservation queue --")
    print_table(status["reservations"], [("StudentId", "Student ID"), ("Name", "Name"),
                                         ("BookingState", "Queue no.")])
    return None


def admin_book_action(action):
    sid = ask_student_id("Student ID (b to cancel)")
    if sid is None:
        print("Cancelled.")
        return None
    book_action(sid, action)
    return None


def circulation_menu():
    options = [
        MenuOption("1", "o", "Borrow a book for a student", lambda: admin_book_action(borrow_service.borrow_book)),
        MenuOption("2", "r", "Return a book for a student", lambda: admin_book_action(borrow_service.return_book)),
        MenuOption("3", "v", "Reserve a book for a student", lambda: admin_book_action(borrow_service.reserve_book)),
        MenuOption("4", "x", "Cancel a reservation for a student",
                   lambda: admin_book_action(borrow_service.cancel_reservation)),
        MenuOption("5", "l", "List all active loans", list_loans_flow),
        MenuOption("6", "h", "View a student's circulation history", history_for_student_flow),
    ]
    return run_menu("Circulation Management", options)


def list_loans_flow():
    rows = borrow_service.list_active_loans()
    print_table(rows, [("StudentId", "Student ID"), ("Name", "Name"), ("BookId", "Book ID"),
                       ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("DueDate", "Due date")])
    return None


def history_for_student_flow():
    sid = ask_student_id()
    if sid is None:
        return None
    history_flow(sid)
    return None


def stats_menu():
    options = [
        MenuOption("1", "s", "System summary", summary_flow),
        MenuOption("2", "w", "Low-stock books", low_stock_flow),
        MenuOption("3", "f", "Circulation frequency", frequency_flow),
        MenuOption("4", "c", "Generate statistical charts", charts_flow),
    ]
    return run_menu("System Statistics", options)


def summary_flow():
    summary = stats_service.get_summary()
    print(f"\n  Total book titles        : {summary['total_books']}")
    print(f"  Total copies             : {summary['total_copies']}")
    print(f"  Copies available         : {summary['available_copies']}")
    print(f"  Total users              : {summary['total_users']}")
    print(f"  Current loans            : {summary['active_loans']}")
    print(f"  Overdue loans            : {summary['overdue_loans']}")
    print(f"  Pending reservations     : {summary['pending_reservations']}")
    print(f"  Titles with low stock    : {summary['low_stock_titles']}")
    return None


def low_stock_flow():
    print(f"\nBooks with fewer than {LOW_STOCK_THRESHOLD} copies in stock:")
    print_table(stats_service.get_low_stock_books(), [("BookName", "Title"), ("BookId", "Book ID"),
                                                      ("NumStorage", "Stock"),
                                                      ("NumCanBorrow", "Available")])
    return None


def frequency_flow():
    print("\nCirculation frequency (most circulated first):")
    print_table(stats_service.get_circulation_frequency(),
                [("BookId", "Book ID"), ("BookName", "Title"), ("CirculationCount", "Loans")])
    return None


def charts_flow():
    paths = stats_service.generate_charts()
    if not paths:
        show_result(False, "No charts were generated (no data, or matplotlib is unavailable).")
        return None
    print("\nCharts saved:")
    for path in paths:
        print(f"  {path}")
    return None


def _choose_format(default):
    raw = prompt(f"Format - 1) CSV  2) JSON  [default {default.upper()}]: ").lower()
    if raw in ("1", "csv"):
        return "csv"
    if raw in ("2", "json"):
        return "json"
    return default


def _ask_file_path(label):
    raw = prompt(f"{label} (b to cancel): ")
    if raw.lower() in ("b", ""):
        return None
    return raw.strip('"').strip("'")


def data_menu():
    options = [
        MenuOption("1", "e", "Export users", export_users_flow),
        MenuOption("2", "x", "Export books", export_books_flow),
        MenuOption("3", "i", "Import users (JSON/CSV)", import_users_flow),
        MenuOption("4", "m", "Import books (JSON/CSV)", import_books_flow),
        MenuOption("5", "k", "Back up database now", backup_now_flow),
        MenuOption("6", "t", "Restore database from backup", restore_flow),
    ]
    return run_menu("Data Import/Export and Backup", options)


def export_users_flow():
    fmt = _choose_format("csv")
    path = data_service.export_users(fmt)
    show_result(bool(path), f"Users exported to {path}" if path else "Export failed. See the system log.")
    return None


def export_books_flow():
    fmt = _choose_format("json")
    path = data_service.export_books(fmt)
    show_result(bool(path), f"Books exported to {path}" if path else "Export failed. See the system log.")
    return None


def import_users_flow():
    path = _ask_file_path("Path to users file (.json or .csv)")
    if path is None:
        return None
    ok, message = data_service.import_users(path)
    show_result(ok, message)
    return None


def import_books_flow():
    path = _ask_file_path("Path to books file (.json or .csv)")
    if path is None:
        return None
    ok, message = data_service.import_books(path)
    show_result(ok, message)
    return None


def backup_now_flow():
    path = backup_service.backup_database()
    show_result(bool(path), f"Backup saved to {path}" if path else "Backup failed. See the system log.")
    return None


def restore_flow():
    backups = backup_service.list_backups()
    if not backups:
        show_result(False, "No backup files were found in data/backup.")
        return None
    print("\nAvailable backups:")
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {path}")
    raw = prompt("Enter the backup number to restore (b to cancel): ")
    if raw.lower() in ("b", ""):
        return None
    if not raw.isdigit() or not 1 <= int(raw) <= len(backups):
        show_result(False, "Invalid backup number.")
        return None
    if not confirm("Restoring replaces all current data. Continue?"):
        print("Restore cancelled.")
        return None
    ok = backup_service.restore_database(backups[int(raw) - 1])
    show_result(ok, "Database restored successfully." if ok else "Restore failed. See the system log.")
    return None


# ----------------------------------------------------------------------------
# System information and help
# ----------------------------------------------------------------------------
def system_info():
    print(f"\n  Application     : {APP_NAME} v{APP_VERSION}")
    print("  Database mode   : SQLite")
    print(f"  Database file   : {db_manager.db_path}")
    print(f"  Connection      : {'OK' if db_manager.test_connection() else 'FAILED'}")
    for table in ("user", "book", "user_book"):
        count = db_manager.execute_query(f"SELECT COUNT(*) AS n FROM {table}")[0]["n"]
        print(f"  Rows in {table:<8}: {count}")
    print(f"  Auto backup     : {'running' if backup_service.is_running() else 'stopped'} "
          f"(every {AUTO_BACKUP_INTERVAL_HOURS} h)")
    print(f"  Operation log   : {FILE_PATHS['operation_log']}")
    print(f"  System log      : {FILE_PATHS['system_log']}")
    return None


def help_menu():
    options = [
        MenuOption("1", "i", "Input format instructions", show_input_help),
        MenuOption("2", "f", "Function descriptions", show_function_help),
        MenuOption("3", "s", "Shortcut keys", show_shortcut_help),
    ]
    run_menu("Help", options)
    return None


def show_input_help():
    print("""
Input format instructions:
  Student ID : 1-20 letters or digits (no special characters).
  Password   : 6-40 characters.
  Name       : 1-20 characters; English or Chinese letters, spaces, '.', ''' and '-'.
  Contact    : optional phone number or e-mail address (up to 30 characters).
  Book ID    : 1-30 letters, digits, '-', '_' or '.' (ISBN recommended).
  Title      : 1-30 characters. Author: 1-20 characters.
  Category   : optional, up to 10 characters. Publisher: optional, up to 30 characters.
  Dates      : YYYY-MM-DD (must be a real calendar date).
  Quantities : non-negative whole numbers.
  Type 'b' at a prompt to go back or cancel (not available for passwords).
""")
    return None


def show_function_help():
    print(f"""
Function descriptions:
  Borrow      : up to {BORROW_LIMIT_USER} books for regular users, {BORROW_LIMIT_ADMIN} for administrators;
                at most {MAX_COPIES_PER_USER} copies of the same book; loan period {LOAN_PERIOD_DAYS} days.
  Return      : returns one copy and restores the available stock.
  Reserve     : joins a first-come queue when a book is out of stock.
  Cancel      : removes your reservation from the queue.
  Search      : fuzzy title search plus exact author, category, book ID and publisher filters.
  Admin tools : user and book management, circulation control, statistics with charts,
                JSON/CSV import and export, and database backup and restore.
""")
    return None


def show_shortcut_help():
    print("""
Shortcut keys:
  Every menu option can be selected by its number or by its shortcut letter.
  b : back to the previous menu (sub-menus only)
  ? : show help from any menu
  Main menu: l login, r register, s search, i system info, h help, q exit.
  Administrator menu: u users, k books, c circulation, s statistics, d data, p user functions, l logout, e exit.
  Regular user menu: o borrow, r return, v reserve, x cancel reservation, f search,
                     m history, t book status, p profile, l logout.
""")
    return None
