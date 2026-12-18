"""Command-line menus for guests, regular users and administrators."""
import os

from cli.console import (
    CANCEL_WORD,
    MenuOption,
    ask_valid,
    confirm,
    pause,
    print_error,
    print_header,
    print_success,
    print_table,
    read_input,
    read_secret,
    show_menu,
)
from config import settings
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.statistics_service import statistics_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.database import TABLE_NAMES, db_manager, get_table_structure
from utils.validators import validator

BOOK_COLUMNS = ["BookId", "BookName", "Auth", "Category", "Publisher", "PublishTime",
                "NumStorage", "NumCanBorrow", "NumBookinged"]


class _Cancelled(Exception):
    """Raised inside update forms when the user types 'cancel'."""


def _report(ok, message):
    if ok:
        print_success(message)
    else:
        print_error(message)
    return ok


def _current_id():
    return auth_service.current_user["StudentId"]


def _ask_update_field(label, current, validate_fn, allow_clear):
    """Prompt for an update. Returns None to keep, '' to clear, or the new value."""
    shown = current if current not in (None, "") else "-"
    hint = " ('-' clears)" if allow_clear else ""
    while True:
        raw = read_input(f"{label} [{shown}]{hint} (blank keeps): ")
        if raw == "":
            return None
        if raw.lower() == CANCEL_WORD:
            raise _Cancelled()
        if allow_clear and raw == "-":
            return ""
        ok, message = validate_fn(raw)
        if ok:
            return raw
        print_error(message)


def ask_new_password():
    """Ask for a new password twice. Returns the password, or None if cancelled."""
    while True:
        password = read_secret("New password (6-20 chars, no spaces; 'cancel' to abort): ")
        if password.strip().lower() == CANCEL_WORD:
            return None
        ok, message = validator.validate_password(password)
        if not ok:
            print_error(message)
            continue
        if read_secret("Confirm password: ") != password:
            print_error("Passwords do not match. Try again.")
            continue
        return password


def print_database_status():
    """Report connection status and display the PRD table structures."""
    print_header("Database Status")
    print(f"  Mode: SQLite    File: {db_manager.db_path}")
    if db_manager.test_connection():
        print_success("Database connection is OK.")
    else:
        print_error("Cannot connect to the database. Check the data directory and file permissions.")
    for table in TABLE_NAMES:
        columns = get_table_structure(table)
        if not columns:
            print_error(f"Table '{table}' is not accessible.")
            continue
        print(f"  Table '{table}':")
        for column in columns:
            flag = "  PRIMARY KEY" if column["pk"] else ""
            print(f"      {column['name']:<14} {(column['type'] or 'TEXT'):<14}{flag}")


# ---------------------------------------------------------------- main menu

def main_menu():
    options = [
        MenuOption("Login", login_action, "l"),
        MenuOption("Register new account", register_action, "r"),
        MenuOption("System information", system_info_action, "i"),
        MenuOption("Help", _help_action, "p"),
        MenuOption("Exit system", lambda: True, "x"),
    ]
    return show_menu("Library Management System - Main Menu", options, back_label="Exit system")


def _help_action():
    from cli.console import show_help_menu
    show_help_menu()


def login_action():
    student_id = ask_valid("Student ID", validator.validate_student_id)
    if student_id is None:
        print("Login cancelled.")
        return False
    password = read_secret("Password: ")
    ok, message = auth_service.login(student_id, password)
    if not ok:
        print_error(message)
        pause()
        return False
    print_success(message)
    try:
        if auth_service.is_admin():
            admin_menu()
        else:
            user_menu()
    finally:
        auth_service.logout()
    print("You have logged out.")
    return False


def register_action():
    print_header("New Account Registration")
    student_id = ask_valid("Student ID (4-10 letters/digits)", validator.validate_student_id)
    if student_id is None:
        print("Registration cancelled.")
        return False
    if user_service.get_user_by_id(student_id):
        print_error(f"Student ID {student_id} is already registered.")
        pause()
        return False
    name = ask_valid("Name", validator.validate_name)
    if name is None:
        print("Registration cancelled.")
        return False
    password = ask_new_password()
    if password is None:
        print("Registration cancelled.")
        return False
    tel = ask_valid("Contact phone/email (optional)", validator.validate_tel, allow_empty=True)
    if tel is None:
        print("Registration cancelled.")
        return False
    _report(*user_service.register_user(student_id, name, password, tel or None))
    pause()
    return False


def system_info_action():
    print_database_status()
    print_header("System Information")
    print(f"  Loan period          : {settings.LOAN_PERIOD_DAYS} days")
    print(f"  Borrow limits        : users {settings.BORROW_LIMIT_USER}, administrators {settings.BORROW_LIMIT_ADMIN}")
    print(f"  Low-stock threshold  : fewer than {settings.LOW_STOCK_THRESHOLD} copies")
    print(f"  Data directory       : {settings.FILE_PATHS['data_dir']}")
    print(f"  Backup directory     : {settings.FILE_PATHS['backup_dir']}")
    print(f"  Chart directory      : {settings.FILE_PATHS['charts_dir']}")
    print(f"  Log file             : {os.path.join(settings.FILE_PATHS['log_dir'], 'system.log')}")
    pause()
    return False


# ---------------------------------------------------------------- role menus

def user_menu(back_label="Logout"):
    options = [
        MenuOption("Borrow a book", borrow_action, "b"),
        MenuOption("Return a book", return_action, "t"),
        MenuOption("Reserve a book", reserve_action, "v"),
        MenuOption("Query books and records", query_menu, "q"),
    ]
    return show_menu(f"User Menu - {auth_service.current_user['Name']}", options, back_label=back_label)


def admin_menu():
    options = [
        MenuOption("User management", user_management_menu, "u"),
        MenuOption("Book management", book_management_menu, "k"),
        MenuOption("Circulation management", circulation_menu, "c"),
        MenuOption("System statistics", statistics_menu, "s"),
        MenuOption("Data management", data_menu, "d"),
        MenuOption("Regular user functions", lambda: user_menu("Back to administrator menu"), "f"),
    ]
    return show_menu(f"Administrator Menu - {auth_service.current_user['Name']}", options, back_label="Logout")


# ---------------------------------------------------------------- circulation actions

def borrow_action(student_id=None):
    student_id = student_id or _current_id()
    book_id = ask_valid("Book ID to borrow", validator.validate_book_id)
    if book_id is None:
        print("Cancelled.")
        return False
    _report(*borrow_service.borrow_book(student_id, book_id))
    pause()
    return False


def return_action(student_id=None):
    student_id = student_id or _current_id()
    book_id = ask_valid("Book ID to return", validator.validate_book_id)
    if book_id is None:
        print("Cancelled.")
        return False
    _report(*borrow_service.return_book(student_id, book_id))
    pause()
    return False


def reserve_action(student_id=None):
    student_id = student_id or _current_id()
    book_id = ask_valid("Book ID to reserve", validator.validate_book_id)
    if book_id is None:
        print("Cancelled.")
        return False
    _report(*borrow_service.reserve_book(student_id, book_id))
    pause()
    return False


def _on_behalf(action):
    student_id = ask_valid("Student ID", validator.validate_student_id)
    if student_id is None:
        print("Cancelled.")
        return False
    return action(student_id)


def query_menu():
    options = [
        MenuOption("Search books", search_books_action, "s"),
        MenuOption("Book status", book_status_action, "t"),
        MenuOption("My borrowing records", lambda: show_records(_current_id()), "r"),
    ]
    return show_menu("Query Menu", options, back_label="Back")


def show_records(student_id):
    records = borrow_service.get_user_records(student_id)
    print_header(f"Borrowing records for {student_id}")
    print("  Currently borrowed:")
    print_table(records["borrowed"], ["BookId", "BookName", "BorrowTime", "DueDate", "Status"])
    print("  Reservations:")
    print_table(records["reservations"], ["BookId", "BookName", "BorrowTime", "Status"])
    print("  Past records:")
    print_table(records["history"], ["BookId", "BookName", "BorrowTime", "ReturnTime", "Status"])
    pause()
    return False


def book_status_action():
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        print("Cancelled.")
        return False
    status = borrow_service.get_book_status(book_id)
    if status is None:
        print_error("Book not found.")
        pause()
        return False
    book = status["book"]
    print_header(f"Book status: {book['BookName']}")
    fields = (("Book ID", "BookId"), ("Author", "Auth"), ("Category", "Category"),
              ("Publisher", "Publisher"), ("Publication date", "PublishTime"),
              ("Total stock", "NumStorage"), ("Available", "NumCanBorrow"),
              ("Reservations", "NumBookinged"))
    for label, key in fields:
        value = book[key] if book[key] not in (None, "") else "-"
        print(f"  {label:<18}: {value}")
    print("  Current borrowers:")
    print_table(status["borrowers"], ["StudentId", "Name", "BorrowTime", "DueDate", "Status"])
    print("  Reservation queue:")
    print_table(status["queue"], ["BookingState", "StudentId", "Name"])
    pause()
    return False


def search_books_action():
    print("  Fill in any criteria; leave blank to skip it.")
    title = ask_valid("Title keyword (fuzzy)", validator.validate_book_name, allow_empty=True)
    author = ask_valid("Author (exact)", validator.validate_author, allow_empty=True)
    category = ask_valid("Category (exact)", validator.validate_category, allow_empty=True)
    book_id = ask_valid("Book ID (exact)", validator.validate_book_id, allow_empty=True)
    publisher = ask_valid("Publisher (exact)", validator.validate_publisher, allow_empty=True)
    values = [title, author, category, book_id, publisher]
    if any(value is None for value in values):
        print("Search cancelled.")
        return False
    results = book_service.search_books(
        title=title or None, author=author or None, category=category or None,
        book_id=book_id or None, publisher=publisher or None,
    )
    print_header(f"Search results ({len(results)})")
    print_table(results, BOOK_COLUMNS)
    pause()
    return False


# ---------------------------------------------------------------- user management

def user_management_menu():
    options = [
        MenuOption("List all users", list_users_action, "l"),
        MenuOption("View user details", view_user_action, "v"),
        MenuOption("Register a new user", register_action, "r"),
        MenuOption("Update user information", update_user_action, "u"),
        MenuOption("Change user permission", set_permission_action, "p"),
        MenuOption("Delete a user", delete_user_action, "d"),
    ]
    return show_menu("User Management", options, back_label="Back")


def list_users_action():
    print_header("All users")
    print_table(user_service.get_all_users(), ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"])
    pause()
    return False


def view_user_action():
    student_id = ask_valid("Student ID", validator.validate_student_id)
    if student_id is None:
        return False
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_error("User not found.")
    else:
        role = "administrator" if int(user["IsAdmin"] or 0) == 1 else "regular user"
        print_header(f"User {student_id}")
        print(f"  Name    : {user['Name']}")
        print(f"  Role    : {role}")
        print(f"  Contact : {user['tel'] or '-'}")
        print(f"  Created : {user['CreateTime']}")
    pause()
    return False


def update_user_action():
    student_id = ask_valid("Student ID to update", validator.validate_student_id)
    if student_id is None:
        print("Cancelled.")
        return False
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_error("User not found.")
        pause()
        return False
    try:
        print("  Leave a field blank to keep its current value.")
        name = _ask_update_field("Name", user["Name"], validator.validate_name, False)
        tel = _ask_update_field("Contact", user["tel"], validator.validate_tel, True)
        password = None
        if read_input("Reset password? (y/n): ").lower() in ("y", "yes"):
            password = ask_new_password()
            if password is None:
                print("Cancelled.")
                return False
    except _Cancelled:
        print("Cancelled.")
        return False
    _report(*user_service.update_user(student_id, name=name, password=password, tel=tel))
    pause()
    return False


def set_permission_action():
    student_id = ask_valid("Student ID", validator.validate_student_id)
    if student_id is None:
        return False
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_error("User not found.")
        pause()
        return False
    is_admin = int(user["IsAdmin"] or 0) == 1
    if student_id == _current_id() and is_admin:
        print_error("You cannot remove your own administrator rights.")
        pause()
        return False
    current = "an administrator" if is_admin else "a regular user"
    print(f"  {user['Name']} ({student_id}) is currently {current}.")
    target = not is_admin
    if not confirm(f"Change this user to {'an administrator' if target else 'a regular user'}?"):
        print("Cancelled.")
        return False
    _report(*user_service.set_admin_flag(student_id, target))
    pause()
    return False


def delete_user_action():
    student_id = ask_valid("Student ID to delete", validator.validate_student_id)
    if student_id is None:
        return False
    if student_id == _current_id():
        print_error("You cannot delete the account you are logged in with.")
        pause()
        return False
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_error("User not found.")
        pause()
        return False
    if not confirm(f"Delete user {student_id} ({user['Name']})? Their history will be removed."):
        print("Cancelled.")
        return False
    _report(*user_service.delete_user(student_id))
    pause()
    return False


# ---------------------------------------------------------------- book management

def book_management_menu():
    options = [
        MenuOption("Add a book", add_book_action, "a"),
        MenuOption("Update book information", update_book_action, "u"),
        MenuOption("Delete a book", delete_book_action, "d"),
        MenuOption("Search books", search_books_action, "s"),
        MenuOption("List all books", list_books_action, "l"),
    ]
    return show_menu("Book Management", options, back_label="Back")


def add_book_action():
    print_header("Add a book")
    book_name = ask_valid("Title (1-30 chars)", validator.validate_book_name)
    if book_name is None:
        print("Cancelled.")
        return False
    book_id = ask_valid("Book ID (ISBN recommended, unique)", validator.validate_book_id)
    if book_id is None:
        print("Cancelled.")
        return False
    if book_service.get_book_by_id(book_id):
        print_error(f"Book ID '{book_id}' already exists. Use 'Update book information' instead.")
        pause()
        return False
    auth = ask_valid("Author (1-20 chars)", validator.validate_author)
    category = ask_valid("Category (optional)", validator.validate_category, allow_empty=True)
    publisher = ask_valid("Publisher (optional)", validator.validate_publisher, allow_empty=True)
    publish_time = ask_valid("Publication date YYYY-MM-DD (optional)", validator.validate_date, allow_empty=True)
    stock = ask_valid("Stock quantity", validator.validate_non_negative_int)
    if None in (auth, category, publisher, publish_time, stock):
        print("Cancelled.")
        return False
    _report(*book_service.add_book(
        book_name, book_id, auth, category or None, publisher or None, publish_time or None, int(stock)
    ))
    pause()
    return False


def update_book_action():
    book_id = ask_valid("Book ID to update", validator.validate_book_id)
    if book_id is None:
        print("Cancelled.")
        return False
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error("Book not found.")
        pause()
        return False
    try:
        print("  Leave a field blank to keep its current value.")
        book_name = _ask_update_field("Title", book["BookName"], validator.validate_book_name, False)
        auth = _ask_update_field("Author", book["Auth"], validator.validate_author, False)
        category = _ask_update_field("Category", book["Category"], validator.validate_category, True)
        publisher = _ask_update_field("Publisher", book["Publisher"], validator.validate_publisher, True)
        publish_time = _ask_update_field("Publication date", book["PublishTime"], validator.validate_date, True)
        stock = _ask_update_field("Stock quantity", book["NumStorage"], validator.validate_non_negative_int, False)
    except _Cancelled:
        print("Cancelled.")
        return False
    _report(*book_service.update_book(
        book_id, book_name=book_name, auth=auth, category=category,
        publisher=publisher, publish_time=publish_time, num_storage=stock,
    ))
    pause()
    return False


def delete_book_action():
    book_id = ask_valid("Book ID to delete", validator.validate_book_id)
    if book_id is None:
        return False
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error("Book not found.")
        pause()
        return False
    print(f"  Title: {book['BookName']}   Stock: {book['NumStorage']}   Reservations: {book['NumBookinged']}")
    if not confirm(f"Delete book '{book_id}'? This cannot be undone."):
        print("Cancelled.")
        return False
    _report(*book_service.delete_book(book_id))
    pause()
    return False


def list_books_action():
    print_header("All books")
    print_table(book_service.get_all_books(), BOOK_COLUMNS)
    pause()
    return False


# ---------------------------------------------------------------- circulation management

def circulation_menu():
    options = [
        MenuOption("Active loans (with overdue status)", active_loans_action, "a"),
        MenuOption("Book status and reservation queue", book_status_action, "b"),
        MenuOption("Borrow on behalf of a user", lambda: _on_behalf(borrow_action), "w"),
        MenuOption("Return on behalf of a user", lambda: _on_behalf(return_action), "r"),
        MenuOption("Reserve on behalf of a user", lambda: _on_behalf(reserve_action), "v"),
        MenuOption("View a user's records", lambda: _on_behalf(show_records), "u"),
    ]
    return show_menu("Circulation Management", options, back_label="Back")


def active_loans_action():
    print_header("Active loans")
    print_table(borrow_service.get_all_active_loans(),
                ["StudentId", "Name", "BookId", "BookName", "BorrowTime", "DueDate", "Status"])
    pause()
    return False


# ---------------------------------------------------------------- statistics

def statistics_menu():
    options = [
        MenuOption("Summary totals", summary_action, "s"),
        MenuOption("Low-stock books (fewer than 3)", low_stock_action, "l"),
        MenuOption("Circulation frequency", frequency_action, "f"),
        MenuOption("Generate charts (PNG)", charts_action, "c"),
    ]
    return show_menu("System Statistics", options, back_label="Back")


def summary_action():
    summary = statistics_service.get_summary()
    print_header("System Summary")
    labels = (
        ("Total book titles", "total_books"),
        ("Total book copies in stock", "total_copies"),
        ("Total users", "total_users"),
        ("Current loans", "active_loans"),
        ("Overdue loans", "overdue_loans"),
        ("Current reservations", "active_reservations"),
    )
    for label, key in labels:
        print(f"  {label:<30}{summary[key]}")
    pause()
    return False


def low_stock_action():
    print_header(f"Books with fewer than {settings.LOW_STOCK_THRESHOLD} copies")
    print_table(statistics_service.get_low_stock_books(), ["BookId", "BookName", "NumStorage"])
    pause()
    return False


def frequency_action():
    print_header("Circulation frequency (highest first)")
    print_table(statistics_service.get_circulation_frequency(), ["BookId", "BookName", "Frequency"])
    pause()
    return False


def charts_action():
    print_header("Chart generation")
    generators = (
        ("Stock bar chart", chart_generator.generate_stock_bar_chart),
        ("Category pie chart", chart_generator.generate_category_pie_chart),
        ("Circulation bar chart", chart_generator.generate_circulation_bar_chart),
    )
    for label, generator in generators:
        path = generator()
        if path:
            print_success(f"{label} saved to {path}")
        else:
            print_error(f"{label} could not be generated (no data or matplotlib unavailable).")
    removed = chart_generator.cleanup_old_charts()
    if removed:
        print(f"  Removed {removed} outdated chart file(s).")
    pause()
    return False


# ---------------------------------------------------------------- data management

def data_menu():
    options = [
        MenuOption("Back up database now", backup_action, "b"),
        MenuOption("Restore database from a backup", restore_action, "r"),
        MenuOption("Export users (CSV)", lambda: export_users_action("csv"), "c"),
        MenuOption("Export users (JSON)", lambda: export_users_action("json"), "j"),
        MenuOption("Export books (CSV)", lambda: export_books_action("csv"), "e"),
        MenuOption("Export books (JSON)", lambda: export_books_action("json"), "x"),
        MenuOption("Import users (JSON/CSV)", import_users_action, "i"),
        MenuOption("Import books (JSON/CSV)", import_books_action, "m"),
    ]
    return show_menu("Data Management", options, back_label="Back")


def _ask_path(default_name):
    default = os.path.join(settings.FILE_PATHS["export_dir"], default_name)
    return read_input(f"File path [{default}]: ") or default


def backup_action():
    path = backup_service.create_backup()
    if path:
        print_success(f"Backup created: {path}")
    else:
        print_error("Backup failed. See logs/system.log for details.")
    pause()
    return False


def restore_action():
    backups = backup_service.list_backups()
    if not backups:
        print_error(f"No backup files found in {settings.FILE_PATHS['backup_dir']}.")
        pause()
        return False
    print_header("Available backups")
    for index, path in enumerate(backups, start=1):
        print(f"  [{index}] {os.path.basename(path)}")
    choice = read_input("Select a backup number (blank to cancel): ")
    if not choice.isdigit() or not 1 <= int(choice) <= len(backups):
        print("Cancelled.")
        return False
    chosen = backups[int(choice) - 1]
    if not confirm(f"Replace the current database with {os.path.basename(chosen)}?"):
        print("Cancelled.")
        return False
    _report(*backup_service.restore_backup(chosen))
    pause()
    return False


def export_users_action(fmt):
    path = _ask_path(f"users.{fmt}")
    _report(*user_service.export_users(path))
    pause()
    return False


def export_books_action(fmt):
    path = _ask_path(f"books.{fmt}")
    _report(*book_service.export_books(path))
    pause()
    return False


def import_users_action():
    path = read_input("Path of the .json or .csv file to import: ")
    if not path:
        print("Cancelled.")
        return False
    ok, message = user_service.import_users(path)
    print(message)
    pause()
    return False


def import_books_action():
    path = read_input("Path of the .json or .csv file to import: ")
    if not path:
        print("Cancelled.")
        return False
    ok, message = book_service.import_books(path)
    print(message)
    pause()
    return False
