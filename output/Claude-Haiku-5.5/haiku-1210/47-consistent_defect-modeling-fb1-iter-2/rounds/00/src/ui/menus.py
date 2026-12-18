"""Multi-level command-line menus with shortcut keys and input validation."""
import getpass
import os
import sqlite3

from config.database_mode import db_mode_manager
from config.settings import (
    BACKUP_INTERVAL_HOURS,
    FILE_PATHS,
    LOAN_PERIOD_DAYS,
    LOW_STOCK_THRESHOLD,
    MAX_BORROW_ADMIN,
    MAX_BORROW_REGULAR,
    MAX_SAME_BOOK_BORROW,
)
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.import_export_service import import_export_service
from services.statistics_service import statistics_service
from services.user_service import user_service
from utils.database import db_manager
from utils.logger import log_error
from utils.validators import validator

BACK_KEYS = ("0", "q", "back")
LINE = "-" * 66


# ----- generic helpers ----------------------------------------------------
def print_header(title):
    print(f"\n{LINE}\n {title}\n{LINE}")


def keep_or(check):
    """Wrap a validator so that an empty value (keep current) is accepted."""
    return lambda value: (True, "") if value == "" else check(value)


def ask_valid(prompt, check, optional=False, secret=False):
    """Prompt until the value passes check. Returns None when the user types 'cancel'."""
    reader = getpass.getpass if secret else input
    while True:
        raw = reader(prompt)
        value = raw if secret else raw.strip()
        if not secret and value.lower() == "cancel":
            return None
        if optional and value == "":
            return ""
        ok, err = check(value)
        if ok:
            return value
        print(f"  Invalid input: {err} (type 'cancel' to abort)")


def ask_path(prompt, default=""):
    value = input(f"{prompt} [{default}]: ").strip() if default else input(f"{prompt}: ").strip()
    return value or default


def confirm(message):
    return input(f"{message} Type 'yes' to confirm: ").strip().lower() == "yes"


def collect(specs):
    """specs: list of (key, prompt, check, optional). Returns dict or None if cancelled."""
    values = {}
    for key, prompt, check, optional in specs:
        value = ask_valid(prompt, check, optional)
        if value is None:
            return None
        values[key] = value
    return values


def print_table(rows, columns):
    if not rows:
        print("  (no records)")
        return
    widths = {}
    for col in columns:
        cells = ["" if row.get(col) is None else str(row.get(col)) for row in rows]
        widths[col] = max([len(col)] + [len(cell) for cell in cells])
    header = " | ".join(col.ljust(widths[col]) for col in columns)
    print("  " + header)
    print("  " + "-" * len(header))
    for row in rows:
        line = " | ".join(
            ("" if row.get(col) is None else str(row.get(col))).ljust(widths[col])
            for col in columns
        )
        print("  " + line)


def current_id():
    return auth_service.current_user["StudentId"]


def run_action(handler):
    try:
        handler()
    except (EOFError, KeyboardInterrupt):
        raise
    except Exception as exc:  # keep the program running on unexpected failures
        log_error("menu_action", f"{type(exc).__name__}: {exc}")
        print("  An unexpected error occurred. The operation was cancelled; please try again.")


def run_menu(title, items, back_label="Back"):
    """items: list of (key, shortcut, label, handler). Returns when a back key is chosen."""
    while True:
        print_header(title)
        for key, shortcut, label, _ in items:
            print(f"  [{key}] {label:<36} (shortcut: {shortcut})")
        print(f"  [0] {back_label:<36} (shortcut: q)")
        print("  Type '?' for help.")
        choice = input("Select an option: ").strip().lower()
        if choice in BACK_KEYS:
            return
        if choice == "?":
            show_help()
            continue
        for key, shortcut, _, handler in items:
            if choice in (key, shortcut):
                run_action(handler)
                break
        else:
            print("  Invalid option. Please try again.")


# ----- help and system information ----------------------------------------
HELP_TEXT = f"""
1. Input formats
   - Student ID : 1-30 letters or digits, no spaces or special characters.
   - Password   : 6-40 characters (stored as an MD5 hash).
   - Name       : 1-20 characters, Chinese or English letters.
   - Contact    : optional, 1-30 characters (phone number or e-mail).
   - Book ID    : 1-30 characters (letters, digits, '-' or '_'); ISBN recommended.
   - Dates      : YYYY-MM-DD (e.g. 2024-05-31), must be a real calendar date.
   - Stock      : non-negative integer.
   - Type 'cancel' at any input prompt to abort the current operation.

2. Functions
   - Regular users: borrow, return, reserve and query circulation/books.
   - Administrators: user management, book management, circulation management,
     statistics and charts, data import/export, backup and recovery.
   - Limits: regular users may hold {MAX_BORROW_REGULAR} books at a time, administrators
     {MAX_BORROW_ADMIN}; at most {MAX_SAME_BOOK_BORROW} copies of the same book; loan period
     {LOAN_PERIOD_DAYS} days.

3. Shortcut keys
   - Every menu entry has a number and a letter shortcut (e.g. '1' or 'b').
   - '0' or 'q' goes back to the previous menu; '?' shows this help.
   - Deletions and restores ask for confirmation by typing 'yes'.
"""


def show_help():
    print_header("Help information")
    print(HELP_TEXT)


def system_info():
    print_header("System information")
    print(f"  Database mode : {db_mode_manager.mode}")
    print(f"  Database file : {db_manager.db_path}")
    print(f"  Connection    : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"  Periodic backup: {'running' if backup_service.periodic_backup_running() else 'stopped'}"
          f" (every {BACKUP_INTERVAL_HOURS} h)")
    print("  Table structure:")
    for name, columns in db_manager.describe_tables().items():
        print(f"    {name}:")
        for col in columns:
            pk = " PRIMARY KEY" if col.get("pk") else ""
            print(f"      {col['name']:<14} {col['type']:<16}{pk}")
    totals = statistics_service.get_totals()
    print(f"  Books: {totals['total_books']}  Users: {totals['total_users']}  "
          f"Active loans: {totals['active_loans']}  Reservations: {totals['reservations']}")


# ----- authentication -----------------------------------------------------
def register_flow():
    print_header("User registration")
    values = collect([
        ("sid", "Student ID (1-30 letters/digits): ", validator.validate_student_id, False),
        ("name", "Name (1-20 characters): ", validator.validate_name, False),
        ("pwd", "Password (6-40 characters): ", validator.validate_password, False),
        ("tel", "Contact (optional, Enter to skip): ",
         lambda v: validator.validate_tel(v, required=False), True),
    ]) if False else _collect_registration()
    if values is None:
        print("  Registration cancelled.")
        return
    ok, message = user_service.register_user(values["sid"], values["name"], values["pwd"],
                                             values["tel"] or None)
    print(f"  {message}")


def _collect_registration():
    sid = ask_valid("Student ID (1-30 letters/digits): ", validator.validate_student_id)
    if sid is None:
        return None
    name = ask_valid("Name (1-20 characters): ", validator.validate_name)
    if name is None:
        return None
    pwd = ask_valid("Password (6-40 characters): ", validator.validate_password, secret=True)
    if pwd is None:
        return None
    tel = ask_valid("Contact (optional, Enter to skip): ",
                    lambda v: validator.validate_tel(v, required=False), optional=True)
    if tel is None:
        return None
    return {"sid": sid, "name": name, "pwd": pwd, "tel": tel}


def login_flow():
    print_header("User login")
    sid = ask_valid("Student ID: ", validator.validate_student_id)
    if sid is None:
        return
    password = getpass.getpass("Password: ")
    ok, message = auth_service.login(sid, password)
    print(f"  {message}")
    if not ok:
        return
    try:
        if auth_service.is_admin():
            admin_menu()
        else:
            user_functions_menu("Logout")
    finally:
        auth_service.logout()
        print("  You have been logged out.")


# ----- regular user functions ---------------------------------------------
def borrow_flow():
    book_id = ask_valid("Book ID to borrow: ", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.borrow_book(current_id(), book_id)
    print(f"  {message}")


def return_flow():
    book_id = ask_valid("Book ID to return: ", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.return_book(current_id(), book_id)
    print(f"  {message}")


def reserve_flow():
    book_id = ask_valid("Book ID to reserve: ", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.reserve_book(current_id(), book_id)
    print(f"  {message}")


def show_my_history():
    print_header("My circulation history")
    data = borrow_service.get_user_circulation(current_id())
    print("  Currently borrowed:")
    print_table(data["borrowing"], ["BookId", "BookName", "BorrowTime", "DueDate", "Overdue"])
    print("\n  Returned (past records):")
    print_table(data["returned"], ["BookId", "BookName", "BorrowTime", "ReturnTime"])
    print("\n  Reservations:")
    print_table(data["reservations"], ["BookId", "BookName", "QueueNumber"])


def search_books_flow():
    print_header("Book search (leave a field empty to skip it)")
    title = ask_valid("Title keyword (fuzzy): ", lambda v: (True, "") if v == "" else
                      validator.validate_book_title(v), optional=True)
    author = ask_valid("Author (exact): ", keep_or(validator.validate_author), optional=True)
    category = ask_valid("Category (exact): ", keep_or(validator.validate_category), optional=True)
    book_id = ask_valid("Book ID (exact): ", keep_or(validator.validate_book_id), optional=True)
    publisher = ask_valid("Publisher (exact): ", keep_or(validator.validate_publisher),
                          optional=True)
    if None in (title, author, category, book_id, publisher):
        print("  Search cancelled.")
        return
    rows = book_service.search_books(title=title, author=author, category=category,
                                     book_id=book_id, publisher=publisher)
    print_table(rows, ["BookId", "BookName", "Auth", "Category", "Publisher", "PublishTime",
                       "NumStorage", "NumCanBorrow", "NumBookinged"])


def book_status_flow():
    book_id = ask_valid("Book ID: ", validator.validate_book_id)
    if book_id is None:
        return
    status = book_service.get_book_status(book_id)
    if status is None:
        print("  Book not found.")
        return
    book = status["book"]
    print_header(f"Book status: {book['BookName']} ({book['BookId']})")
    print(f"  Author: {book['Auth']}  Category: {book['Category']}  Publisher: {book['Publisher']}")
    print(f"  Publication date: {book['PublishTime']}")
    print(f"  Stock: {book['NumStorage']}  Available: {book['NumCanBorrow']}  "
          f"Reserved: {book['NumBookinged']}")
    print("  Active loans:")
    print_table(status["active_loans"], ["StudentId", "Name", "BorrowTime"])
    print("  Reservation queue:")
    print_table(status["reservations"], ["QueueNumber", "StudentId", "Name"])


def query_menu():
    items = [
        ("1", "h", "My circulation history", show_my_history),
        ("2", "s", "Search books", search_books_flow),
        ("3", "t", "Book status", book_status_flow),
    ]
    run_menu("Query menu", items, back_label="Back")


def user_functions_menu(back_label="Logout"):
    items = [
        ("1", "b", "Borrow a book", borrow_flow),
        ("2", "r", "Return a book", return_flow),
        ("3", "v", "Reserve a book", reserve_flow),
        ("4", "e", "Query information", query_menu),
    ]
    run_menu(f"User menu - {auth_service.current_user['Name']}", items, back_label=back_label)


# ----- administrator menus ------------------------------------------------
def admin_menu():
    items = [
        ("1", "u", "User management", user_management_menu),
        ("2", "k", "Book management", book_management_menu),
        ("3", "c", "Circulation management", circulation_menu),
        ("4", "s", "System statistics and charts", statistics_flow),
        ("5", "d", "Data import / export", data_menu),
        ("6", "p", "Backup and recovery", backup_menu),
        ("7", "f", "Regular user functions", lambda: user_functions_menu("Back to admin menu")),
    ]
    run_menu(f"Administrator menu - {auth_service.current_user['Name']}", items,
             back_label="Logout")


# user management
def list_users_flow():
    print_table(user_service.get_all_users(),
                ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"])


def add_user_flow():
    register_flow()


def update_user_flow():
    sid = ask_valid("Student ID to update: ", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
        return
    name = ask_valid(f"New name [{user['Name']}] (Enter to keep): ",
                     keep_or(validator.validate_name), optional=True)
    if name is None:
        return
    pwd = ask_valid("New password (Enter to keep): ", keep_or(validator.validate_password),
                    optional=True, secret=True)
    if pwd is None:
        return
    tel = ask_valid(f"New contact [{user['tel'] or '-'}] (Enter to keep): ",
                    keep_or(lambda v: validator.validate_tel(v, required=False)), optional=True)
    if tel is None:
        return
    ok, message = user_service.update_user(sid, name=name or None, password=pwd or None,
                                           tel=tel or None)
    print(f"  {message}")


def set_permission_flow():
    sid = ask_valid("Student ID: ", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
        return
    level = ask_valid(f"New privilege 0=regular, 1=administrator [current {user['IsAdmin']}]: ",
                      lambda v: (True, "") if v in ("0", "1") else (False, "Enter 0 or 1."))
    if level is None:
        return
    if sid == auth_service.actor_id() and level == "0":
        print("  You cannot remove your own administrator privilege.")
        return
    ok, message = user_service.set_permission(sid, level == "1")
    print(f"  {message}")


def delete_user_flow():
    sid = ask_valid("Student ID to delete: ", validator.validate_student_id)
    if sid is None:
        return
    if sid == auth_service.actor_id():
        print("  You cannot delete the account you are logged in with.")
        return
    if user_service.get_user_by_id(sid) is None:
        print("  User not found.")
        return
    if not confirm(f"Delete user {sid}?"):
        print("  Deletion cancelled.")
        return
    ok, message = user_service.delete_user(sid)
    print(f"  {message}")


def user_management_menu():
    items = [
        ("1", "l", "List all users", list_users_flow),
        ("2", "a", "Add user", add_user_flow),
        ("3", "m", "Update user information", update_user_flow),
        ("4", "p", "Set user privilege", set_permission_flow),
        ("5", "x", "Delete user", delete_user_flow),
    ]
    run_menu("User management", items, back_label="Back")


# book management
def add_book_flow():
    print_header("Add book")
    values = collect([
        ("title", "Book title (1-30 characters): ", validator.validate_book_title, False),
        ("book_id", "Book ID (ISBN recommended, 1-30): ", validator.validate_book_id, False),
        ("author", "Author (1-20 characters): ", validator.validate_author, False),
        ("category", "Category (optional, 1-10): ", validator.validate_category, True),
        ("publisher", "Publisher (optional, 1-30): ", validator.validate_publisher, True),
        ("publish_time", "Publication date (YYYY-MM-DD, optional): ",
         lambda v: validator.validate_date(v, required=False), True),
        ("stock", "Stock quantity (non-negative integer): ", validator.validate_stock, False),
    ])
    if values is None:
        print("  Operation cancelled.")
        return
    ok, message = book_service.add_book(
        values["title"], values["book_id"], values["author"],
        values["category"] or None, values["publisher"] or None,
        values["publish_time"] or None, int(values["stock"]))
    print(f"  {message}")


def update_book_flow():
    book_id = ask_valid("Book ID to modify: ", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  Book not found.")
        return
    print("  Press Enter to keep the current value.")
    specs = [
        ("book_name", f"Title [{book['BookName']}]: ", validator.validate_book_title),
        ("author", f"Author [{book['Auth']}]: ", validator.validate_author),
        ("category", f"Category [{book['Category'] or '-'}]: ", validator.validate_category),
        ("publisher", f"Publisher [{book['Publisher'] or '-'}]: ", validator.validate_publisher),
        ("publish_time", f"Publication date [{book['PublishTime'] or '-'}]: ",
         lambda v: validator.validate_date(v, required=False)),
        ("num_storage", f"Stock quantity [{book['NumStorage']}]: ", validator.validate_stock),
    ]
    changes = {}
    for key, prompt, check in specs:
        value = ask_valid(prompt, keep_or(check), optional=True)
        if value is None:
            print("  Operation cancelled.")
            return
        if value != "":
            changes[key] = int(value) if key == "num_storage" else value
    if not changes:
        print("  No changes were made.")
        return
    ok, message = book_service.update_book(book_id, **changes)
    print(f"  {message}")


def delete_book_flow():
    book_id = ask_valid("Book ID to delete: ", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  Book not found.")
        return
    if not confirm(f"Delete book '{book['BookName']}' ({book_id})?"):
        print("  Deletion cancelled.")
        return
    ok, message = book_service.delete_book(book_id)
    print(f"  {message}")


def list_books_flow():
    print_table(book_service.get_all_books(),
                ["BookId", "BookName", "Auth", "Category", "NumStorage", "NumCanBorrow",
                 "NumBookinged"])


def book_management_menu():
    items = [
        ("1", "a", "Add book", add_book_flow),
        ("2", "m", "Modify book", update_book_flow),
        ("3", "x", "Delete book", delete_book_flow),
        ("4", "s", "Search books", search_books_flow),
        ("5", "t", "Book status", book_status_flow),
        ("6", "l", "List all books", list_books_flow),
    ]
    run_menu("Book management", items, back_label="Back")


# circulation management
def return_on_behalf_flow():
    sid = ask_valid("Student ID: ", validator.validate_student_id)
    if sid is None:
        return
    book_id = ask_valid("Book ID: ", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.return_book(sid, book_id)
    print(f"  {message}")


def circulation_menu():
    items = [
        ("1", "l", "Active loans", lambda: print_table(
            borrow_service.get_active_loans(),
            ["StudentId", "Name", "BookId", "BookName", "BorrowTime", "DueDate", "Overdue"])),
        ("2", "v", "Reservation queue", lambda: print_table(
            borrow_service.get_active_reservations(),
            ["BookId", "BookName", "QueueNumber", "StudentId", "Name"])),
        ("3", "r", "Return a book on behalf of a user", return_on_behalf_flow),
    ]
    run_menu("Circulation management", items, back_label="Back")


# statistics
def statistics_flow():
    print_header("System statistics")
    totals = statistics_service.get_totals()
    for key, value in totals.items():
        print(f"  {key.replace('_', ' ').capitalize():<18}: {value}")
    print(f"\n  Low-stock books (stock below {LOW_STOCK_THRESHOLD}):")
    print_table(statistics_service.get_low_stock_books(), ["BookId", "BookName", "NumStorage"])
    print("\n  Circulation frequency (most circulated first):")
    print_table(statistics_service.get_circulation_frequency(), ["BookId", "BookName", "Times"])
    if input("\n  Generate statistical charts (PNG)? (y/n): ").strip().lower() == "y":
        paths = statistics_service.generate_charts()
        if paths:
            for path in paths:
                print(f"  Chart saved: {path}")
        else:
            print("  No chart data available or chart generation failed.")


# data import / export
def export_users_flow():
    default = os.path.join(FILE_PATHS["data_dir"], "export_users.csv")
    path = ask_path("Output file (.csv or .json)", default)
    ok, message = import_export_service.export_users(path)
    print(f"  {message}")


def export_books_flow():
    default = os.path.join(FILE_PATHS["data_dir"], "export_books.json")
    path = ask_path("Output file (.json or .csv)", default)
    ok, message = import_export_service.export_books(path)
    print(f"  {message}")


def import_users_flow():
    path = ask_path("User data file to import (.json or .csv)")
    if not path:
        print("  Import cancelled.")
        return
    ok, message = import_export_service.import_users(path)
    print(f"  {message}")


def import_books_flow():
    path = ask_path("Book data file to import (.json or .csv)")
    if not path:
        print("  Import cancelled.")
        return
    ok, message = import_export_service.import_books(path)
    print(f"  {message}")


def data_menu():
    items = [
        ("1", "e", "Export users", export_users_flow),
        ("2", "o", "Export books", export_books_flow),
        ("3", "i", "Import users", import_users_flow),
        ("4", "m", "Import books", import_books_flow),
    ]
    run_menu("Data import / export", items, back_label="Back")


# backup and recovery
def backup_now_flow():
    path = backup_service.backup_database()
    print(f"  Backup saved to {path}" if path else "  Backup failed. See logs/system.log.")


def list_backups_flow():
    backups = backup_service.list_backups()
    if not backups:
        print("  No backups found.")
    for index, path in enumerate(backups, 1):
        print(f"  {index}. {path}")


def restore_flow():
    backups = backup_service.list_backups()
    if not backups:
        print("  No backups found.")
        return
    for index, path in enumerate(backups, 1):
        print(f"  {index}. {path}")
    choice = input("Enter the backup number to restore (or Enter to cancel): ").strip()
    if not choice.isdigit() or not (1 <= int(choice) <= len(backups)):
        print("  Restore cancelled.")
        return
    selected = backups[int(choice) - 1]
    if not confirm(f"Restore the database from {os.path.basename(selected)}? Current data will be replaced"):
        print("  Restore cancelled.")
        return
    ok, message = backup_service.restore_database(selected)
    print(f"  {message}")


def periodic_status_flow():
    state = "running" if backup_service.periodic_backup_running() else "stopped"
    print(f"  Periodic backup is {state} (every {BACKUP_INTERVAL_HOURS} hour(s)).")
    if state == "stopped":
        backup_service.start_periodic_backup()
        print("  Periodic backup has been started.")


def backup_menu():
    items = [
        ("1", "b", "Backup now", backup_now_flow),
        ("2", "l", "List backups", list_backups_flow),
        ("3", "r", "Restore from backup", restore_flow),
        ("4", "p", "Periodic backup status", periodic_status_flow),
    ]
    run_menu("Backup and recovery", items, back_label="Back")


# ----- main menu ----------------------------------------------------------
def main_menu():
    items = [
        ("1", "l", "User login", login_flow),
        ("2", "r", "User registration", register_flow),
        ("3", "i", "System information", system_info),
        ("4", "h", "Help information", show_help),
    ]
    run_menu("Library Management System - Main Menu", items, back_label="Exit system")
