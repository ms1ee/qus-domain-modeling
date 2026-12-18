"""Multi-level command-line menus and the interactive flows behind them."""

import functools
import os

from cli.console import EXIT, Menu, MenuItem, ask, confirm, pause, print_header, print_table
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS, ensure_directories
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager, init_database
from utils.logger import log_error, log_operation, log_system_event
from utils.validators import validator

# ---------------------------------------------------------------- column specs

BOOK_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"),
    ("Category", "Category"), ("Publisher", "Publisher"), ("PublishTime", "Pub. date"),
    ("NumStorage", "Stock"), ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved"),
]
USER_COLUMNS = [
    ("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
    ("Tel", "Contact"), ("CreateTime", "Created"),
]
LOAN_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
    ("DueDate", "Due"), ("Overdue", "Overdue"),
]
RESERVATION_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("BookingState", "Queue #")]
HISTORY_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("ReturnTime", "Returned"),
]
BORROWER_COLUMNS = [
    ("StudentId", "Student ID"), ("Name", "Name"), ("BorrowTime", "Borrowed"), ("DueDate", "Due"),
]
QUEUE_COLUMNS = [("BookingState", "Queue #"), ("StudentId", "Student ID"), ("Name", "Name")]
ADMIN_LOAN_COLUMNS = [
    ("StudentId", "Student ID"), ("Name", "Name"), ("BookId", "Book ID"), ("BookName", "Title"),
    ("BorrowTime", "Borrowed"), ("DueDate", "Due"), ("Overdue", "Overdue"),
]
RESERVATION_QUEUE_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("BookingState", "Queue #"),
    ("StudentId", "Student ID"), ("Name", "Name"),
]
LOW_STOCK_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"),
    ("NumCanBorrow", "Current stock"), ("NumStorage", "Total stock"),
]
FREQUENCY_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("Frequency", "Times circulated")]

BOOK_FIELDS = [
    ("book_name", "Title (1-30 characters)", validator.validate_book_title, False),
    ("book_id", "Book ID (letters/digits/hyphen, ISBN recommended)", validator.validate_book_id, False),
    ("auth", "Author (1-20 characters)", validator.validate_author, False),
    ("category", "Category (optional, 1-10 characters)", validator.validate_category, True),
    ("publisher", "Publisher (optional, 1-30 characters)", validator.validate_publisher, True),
    ("publish_time", "Publication date YYYY-MM-DD (optional)", validator.validate_optional_date, True),
    ("num_storage", "Stock quantity (non-negative integer)", validator.validate_stock, False),
]
BOOK_UPDATE_FIELDS = [(k, l, v, True) for k, l, v, _ in BOOK_FIELDS if k != "book_id"]

SEARCH_FIELDS = {
    "1": ("title", "Fuzzy title"),
    "2": ("author", "Author (exact)"),
    "3": ("category", "Category"),
    "4": ("book_id", "Book ID (exact)"),
    "5": ("publisher", "Publisher (exact)"),
}


# ---------------------------------------------------------------- decorators & helpers

def admin_only(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_admin():
            print("  Permission denied: this function is available to administrators only.")
            log_operation("PERMISSION_DENIED", auth_service.operator_id(), func.__name__)
            return None
        return func(*args, **kwargs)
    return wrapper


def login_required(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_logged_in():
            print("  Please log in first.")
            return None
        return func(*args, **kwargs)
    return wrapper


def _cancelled():
    print("  Operation cancelled.")
    return None


def _report(ok, msg):
    print(f"\n  {'SUCCESS' if ok else 'FAILED'}: {msg}")


def _done(ok, msg):
    _report(ok, msg)
    pause()


def _validate_path(value):
    if not value.strip():
        return False, "Path cannot be empty."
    return True, ""


def _current_student_id() -> str:
    return auth_service.current_user.studentId


def _open(builder):
    return lambda: builder().run()


def _book_row(book) -> dict:
    return {
        "BookId": book.bookId, "BookName": book.bookName, "Auth": book.author,
        "Category": book.category, "Publisher": book.publisher, "PublishTime": book.publishTime,
        "NumStorage": book.numStorage, "NumCanBorrow": book.numCanBorrow, "NumBookinged": book.numBooked,
    }


def _user_row(user) -> dict:
    return {
        "StudentId": user.studentId, "Name": user.name, "Role": user.role,
        "Tel": user.tel, "CreateTime": user.createTime,
    }


def _print_book_details(book) -> None:
    print(f"  Book ID   : {book.bookId}")
    print(f"  Title     : {book.bookName}")
    print(f"  Author    : {book.author}")
    print(f"  Category  : {book.category or '-'}")
    print(f"  Publisher : {book.publisher or '-'}")
    print(f"  Published : {book.publishTime or '-'}")
    print(f"  Stock     : {book.numStorage}")
    print(f"  Available : {book.numCanBorrow}")
    print(f"  Reserved  : {book.numBooked}")


def _prompt_fields(spec, allow_skip=False):
    """Prompt for a list of (key, label, validator, optional) specs. None if cancelled."""
    values = {}
    for key, label, validate, optional in spec:
        value = ask(label, validate, optional=optional or allow_skip)
        if value is None:
            return None
        if value != "":
            values[key] = value
    return values


def show_ready_reservations(student_id) -> None:
    for row in borrow_service.get_ready_reservations(student_id):
        print(f"  NOTICE: '{row['BookName']}' (ID {row['BookId']}) is available now. Use Borrow to take it.")


# ---------------------------------------------------------------- main-level flows

def login_flow():
    print_header("Log in")
    student_id = ask("Student ID", validator.validate_student_id)
    if student_id is None:
        return _cancelled()
    password = ask("Password", secret=True)
    if password is None:
        return _cancelled()
    ok, msg = auth_service.login(student_id, password)
    _report(ok, msg)
    if not ok:
        pause()
        return None
    user = auth_service.current_user
    show_ready_reservations(user.studentId)
    try:
        if user.is_admin:
            return build_admin_menu().run()
        return build_user_menu().run()
    finally:
        auth_service.logout()


def register_flow():
    print_header("Register new account")
    print("  Student ID: 4-10 letters or digits. Type /cancel at any prompt to abort.")
    student_id = ask("Student ID", validator.validate_student_id)
    if student_id is None:
        return _cancelled()
    name = ask("Name (1-20 characters)", validator.validate_name)
    if name is None:
        return _cancelled()
    password = ask("Password (6-32 characters)", validator.validate_password, secret=True)
    if password is None:
        return _cancelled()
    confirm_password = ask("Confirm password", secret=True)
    if confirm_password is None:
        return _cancelled()
    if confirm_password != password:
        return _done(False, "The passwords do not match.")
    tel = ask("Contact phone or email (optional)", validator.validate_tel, optional=True)
    if tel is None:
        return _cancelled()
    ok, msg = user_service.register_user(student_id, name, password, tel or None)
    return _done(ok, msg)


def show_system_info():
    print_header("System information")
    print(f"  Database mode : {db_mode_manager.mode}")
    print(f"  Database file : {db_manager.db_path}")
    print(f"  Connection    : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"  Log file      : {os.path.join(FILE_PATHS['log_dir'], 'system.log')}")
    print(f"  Charts folder : {FILE_PATHS['charts_dir']}")
    print(f"  Backups       : {len(backup_service.list_backups())} file(s) in {FILE_PATHS['backup_dir']}")
    summary = stats_service.get_summary()
    if summary:
        print(f"  Users         : {summary['total_users']}")
        print(f"  Books         : {summary['total_books']}")
        print(f"  Active loans  : {summary['active_loans']}")
        print(f"  Reservations  : {summary['active_reservations']}")
    pause()
    return None


def _help_input():
    print_header("Input format instructions")
    print("  Student ID : 4-10 letters or digits (no spaces or symbols).")
    print("  Name       : 1-20 characters; Chinese and English letters are accepted.")
    print("  Password   : 6-32 characters; stored as an MD5 hash.")
    print("  Contact    : optional phone number (digits, +, -, spaces) or email address.")
    print("  Book ID    : 1-30 letters, digits or hyphens (ISBN recommended); must be unique.")
    print("  Title      : 1-30 characters; Author: 1-20; Category: 1-10; Publisher: 1-30.")
    print("  Dates      : YYYY-MM-DD, e.g. 2024-03-15 (validated as a real calendar date).")
    print("  Stock      : non-negative whole number.")
    print("  A default administrator account is created on first run (see config/settings.py).")
    pause()


def _help_functions():
    print_header("Function descriptions")
    print("  Regular users : borrow, return, reserve (queue when out of stock), search books,")
    print("                  view personal circulation records, check book status.")
    print("  Administrators: user management, book management (add/update/delete/search),")
    print("                  circulation management, statistics and charts, data import/export,")
    print("                  backup and restore.")
    print(f"  Limits        : regular users may borrow up to {__import__('config.settings', fromlist=['x']).MAX_BORROW_USER} books,")
    print(f"                  administrators up to {__import__('config.settings', fromlist=['x']).MAX_BORROW_ADMIN}. Loan period: 30 days.")
    pause()


def _help_shortcuts():
    print_header("Shortcut keys")
    print("  Numbers 1..n select an item; the letter in brackets is a shortcut key.")
    print("  0 or q : go back to the previous menu.")
    print("  h      : show help from any menu.")
    print("  /cancel: abort the current input prompt.")
    print("  Main menu: l = log in, r = register, i = system information, x = exit.")
    pause()


def show_help_menu():
    Menu("Help", [
        MenuItem("Input format instructions", _help_input, "i"),
        MenuItem("Function descriptions", _help_functions, "f"),
        MenuItem("Shortcut keys", _help_shortcuts, "k"),
    ]).run()
    return None


# ---------------------------------------------------------------- regular user functions

def build_user_menu():
    return Menu("User Menu", [
        MenuItem("Borrow a book", user_borrow_flow, "b"),
        MenuItem("Return a book", user_return_flow, "r"),
        MenuItem("Reserve a book (queue)", user_reserve_flow, "v"),
        MenuItem("Search books", search_books_flow, "s"),
        MenuItem("My circulation records", my_records_flow, "c"),
        MenuItem("Book status", book_status_flow, "t"),
    ], help_callback=show_help_menu)


@login_required
def user_borrow_flow():
    print_header("Borrow a book")
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return _cancelled()
    ok, msg = borrow_service.borrow_book(_current_student_id(), book_id)
    return _done(ok, msg)


@login_required
def user_return_flow():
    print_header("Return a book")
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return _cancelled()
    ok, msg = borrow_service.return_book(_current_student_id(), book_id)
    return _done(ok, msg)


@login_required
def user_reserve_flow():
    print_header("Reserve a book")
    print("  Reservations are only accepted for books that are currently out of stock.")
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return _cancelled()
    ok, msg = borrow_service.reserve_book(_current_student_id(), book_id)
    return _done(ok, msg)


@login_required
def my_records_flow():
    print_header("My circulation records")
    result = borrow_service.get_user_loans(_current_student_id())
    if result is None:
        return _done(False, "Circulation records could not be loaded.")
    print("\n  Currently borrowed:")
    print_table(result["current"], LOAN_COLUMNS)
    print("\n  Reservations:")
    print_table(result["reservations"], RESERVATION_COLUMNS)
    print("\n  History (returned):")
    print_table(result["history"], HISTORY_COLUMNS)
    pause()
    return None


SEARCH_MENU_TEXT = "  1. Title (fuzzy)  2. Author (exact)  3. Category  4. Book ID (exact)  5. Publisher (exact)"


def search_books_flow():
    print_header("Search books")
    conditions = {}
    while True:
        print(SEARCH_MENU_TEXT)
        choice = ask("Choose a condition (1-5)", lambda v: (v in SEARCH_FIELDS, "Enter a number from 1 to 5."))
        if choice is None:
            return _cancelled()
        key, label = SEARCH_FIELDS[choice]
        validate = validator.validate_book_id if key == "book_id" else validator.validate_search_term
        value = ask(label, validate)
        if value is None:
            return _cancelled()
        conditions[key] = value.strip()
        if not confirm("Add another condition (conditions are combined with AND)?"):
            break
    books = book_service.search_books(**conditions)
    print_table([_book_row(book) for book in books], BOOK_COLUMNS)
    print(f"  {len(books)} book(s) found.")
    pause()
    return None


def book_status_flow():
    print_header("Book status")
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return _cancelled()
    status = book_service.get_book_status(book_id)
    if not status:
        return _done(False, f"Book ID '{book_id}' was not found.")
    _print_book_details(status["book"])
    print("\n  Current borrowers:")
    print_table(status["borrowers"], BORROWER_COLUMNS)
    print("\n  Reservation queue:")
    print_table(status["queue"], QUEUE_COLUMNS)
    pause()
    return None


@login_required
def list_all_books_flow():
    print_header("All books")
    books = book_service.get_all_books()
    print_table([_book_row(book) for book in books], BOOK_COLUMNS)
    print(f"  {len(books)} book(s).")
    pause()
    return None


# ---------------------------------------------------------------- administrator menus

def build_admin_menu():
    return Menu("Administrator Menu", [
        MenuItem("User management", _open(build_user_mgmt_menu), "u"),
        MenuItem("Book management", _open(build_book_menu), "k"),
        MenuItem("Circulation management", _open(build_circulation_menu), "c"),
        MenuItem("System statistics", _open(build_stats_menu), "a"),
        MenuItem("Data import/export & backup", _open(build_data_menu), "d"),
        MenuItem("Regular user functions", _open(build_user_menu), "f"),
    ], help_callback=show_help_menu)


def build_book_menu():
    return Menu("Administrator > Book Management", [
        MenuItem("Add a book", add_book_flow, "a"),
        MenuItem("Update a book", update_book_flow, "u"),
        MenuItem("Delete a book", delete_book_flow, "d"),
        MenuItem("Search books", search_books_flow, "s"),
        MenuItem("Book status", book_status_flow, "t"),
        MenuItem("List all books", list_all_books_flow, "l"),
    ], help_callback=show_help_menu)


def build_user_mgmt_menu():
    return Menu("Administrator > User Management", [
        MenuItem("List all users", list_users_flow, "l"),
        MenuItem("Register new user", admin_register_flow, "n"),
        MenuItem("View user", view_user_flow, "v"),
        MenuItem("Update user information", update_user_flow, "u"),
        MenuItem("Change user privilege", change_privilege_flow, "p"),
        MenuItem("Delete user", delete_user_flow, "d"),
    ], help_callback=show_help_menu)


def build_circulation_menu():
    return Menu("Administrator > Circulation Management", [
        MenuItem("Active loans", active_loans_flow, "l"),
        MenuItem("Overdue books", overdue_flow, "o"),
        MenuItem("Reservation queues", reservation_queue_flow, "e"),
        MenuItem("Borrow on behalf of a user", borrow_on_behalf_flow, "b"),
        MenuItem("Return on behalf of a user", return_on_behalf_flow, "r"),
    ], help_callback=show_help_menu)


def build_stats_menu():
    return Menu("Administrator > System Statistics", [
        MenuItem("Summary", stats_summary_flow, "s"),
        MenuItem("Low-stock books", low_stock_flow, "w"),
        MenuItem("Circulation frequency", frequency_flow, "f"),
        MenuItem("Generate charts (PNG)", charts_flow, "g"),
    ], help_callback=show_help_menu)


def build_data_menu():
    return Menu("Administrator > Data & Backup", [
        MenuItem("Export users (CSV)", export_users_flow, "e"),
        MenuItem("Export books (JSON)", export_books_flow, "o"),
        MenuItem("Import books (JSON/CSV)", import_books_flow, "i"),
        MenuItem("Import users (JSON/CSV)", import_users_flow, "m"),
        MenuItem("Backup database now", backup_now_flow, "p"),
        MenuItem("Restore from backup", restore_flow, "z"),
        MenuItem("List backups", list_backups_flow, "t"),
    ], help_callback=show_help_menu)


# ---------------------------------------------------------------- book management

@admin_only
def add_book_flow():
    print_header("Add a new book")
    values = _prompt_fields(BOOK_FIELDS)
    if values is None:
        return _cancelled()
    ok, msg = book_service.add_book(
        values["book_name"], values["book_id"], values["auth"],
        values.get("category") or None, values.get("publisher") or None,
        values.get("publish_time") or None, int(values["num_storage"]),
    )
    return _done(ok, msg)


@admin_only
def update_book_flow():
    print_header("Update a book")
    book_id = ask("Book ID to update", validator.validate_book_id)
    if book_id is None:
        return _cancelled()
    book = book_service.get_book_by_id(book_id)
    if book is None:
        return _done(False, f"Book ID '{book_id}' was not found.")
    _print_book_details(book)
    print("  Leave a field blank to keep its current value.")
    values = _prompt_fields(BOOK_UPDATE_FIELDS, allow_skip=True)
    if values is None:
        return _cancelled()
    if not values:
        return _done(False, "No changes were entered.")
    kwargs = {
        "book_name": values.get("book_name"),
        "auth": values.get("auth"),
        "category": values.get("category"),
        "publisher": values.get("publisher"),
        "publish_time": values.get("publish_time"),
        "num_storage": int(values["num_storage"]) if "num_storage" in values else None,
    }
    ok, msg = book_service.update_book(book.bookId, **kwargs)
    return _done(ok, msg)


@admin_only
def delete_book_flow():
    print_header("Delete a book")
    book_id = ask("Book ID to delete", validator.validate_book_id)
    if book_id is None:
        return _cancelled()
    book = book_service.get_book_by_id(book_id)
    if book is None:
        return _done(False, f"Book ID '{book_id}' was not found.")
    _print_book_details(book)
    if not confirm(f"Permanently delete '{book.bookName}' (ID {book.bookId})?"):
        return _done(False, "Deletion was not confirmed; nothing was deleted.")
    ok, msg = book_service.delete_book(book.bookId)
    return _done(ok, msg)


# ---------------------------------------------------------------- user management

@admin_only
def list_users_flow():
    print_header("All users")
    users = user_service.get_all_users()
    print_table([_user_row(user) for user in users], USER_COLUMNS)
    print(f"  {len(users)} user(s).")
    pause()
    return None


@admin_only
def admin_register_flow():
    return register_flow()


@admin_only
def view_user_flow():
    student_id = ask("Student ID", validator.validate_student_id)
    if student_id is None:
        return _cancelled()
    user = user_service.get_user_by_id(student_id)
    if user is None:
        return _done(False, "User not found.")
    print(f"  Student ID : {user.studentId}")
    print(f"  Name       : {user.name}")
    print(f"  Role       : {user.role}")
    print(f"  Contact    : {user.tel or '-'}")
    print(f"  Created    : {user.createTime}")
    print(f"  Updated    : {user.updateTime}")
    pause()
    return None


@admin_only
def update_user_flow():
    print_header("Update user information")
    student_id = ask("Student ID", validator.validate_student_id)
    if student_id is None:
        return _cancelled()
    if user_service.get_user_by_id(student_id) is None:
        return _done(False, "User not found.")
    print("  Leave a field blank to keep its current value.")
    name = ask("New name", validator.validate_name, optional=True)
    if name is None:
        return _cancelled()
    password = ask("New password", validator.validate_password, optional=True, secret=True)
    if password is None:
        return _cancelled()
    tel = ask("New contact", validator.validate_tel, optional=True)
    if tel is None:
        return _cancelled()
    if name == "" and password == "" and tel == "":
        return _done(False, "No changes were entered.")
    ok, msg = user_service.update_user(
        student_id,
        name=name or None,
        password=password or None,
        tel=tel or None,
    )
    return _done(ok, msg)


@admin_only
def change_privilege_flow():
    print_header("Change user privilege")
    student_id = ask("Student ID", validator.validate_student_id)
    if student_id is None:
        return _cancelled()
    role = ask("New role (1 = administrator, 0 = regular user)",
               lambda v: (v in ("0", "1"), "Enter 0 or 1."))
    if role is None:
        return _cancelled()
    ok, msg = user_service.set_privilege(student_id, role == "1", auth_service.operator_id())
    return _done(ok, msg)


@admin_only
def delete_user_flow():
    print_header("Delete user")
    student_id = ask("Student ID to delete", validator.validate_student_id)
    if student_id is None:
        return _cancelled()
    if user_service.get_user_by_id(student_id) is None:
        return _done(False, "User not found.")
    if not confirm(f"Permanently delete user {student_id.strip()} and their records?"):
        return _done(False, "Deletion was not confirmed; nothing was deleted.")
    ok, msg = user_service.delete_user(student_id, auth_service.operator_id())
    return _done(ok, msg)


# ---------------------------------------------------------------- circulation management

@admin_only
def active_loans_flow():
    print_header("Active loans")
    rows = borrow_service.list_active_loans()
    print_table(rows, ADMIN_LOAN_COLUMNS)
    print(f"  {len(rows)} active loan(s).")
    pause()
    return None


@admin_only
def overdue_flow():
    print_header("Overdue books")
    rows = [row for row in borrow_service.list_active_loans() if row["Overdue"] == "Yes"]
    print_table(rows, ADMIN_LOAN_COLUMNS)
    print(f"  {len(rows)} overdue loan(s).")
    pause()
    return None


@admin_only
def reservation_queue_flow():
    print_header("Reservation queues")
    print_table(borrow_service.list_reservation_queues(), RESERVATION_QUEUE_COLUMNS)
    pause()
    return None


@admin_only
def borrow_on_behalf_flow():
    print_header("Borrow on behalf of a user")
    student_id = ask("Student ID", validator.validate_student_id)
    if student_id is None:
        return _cancelled()
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return _cancelled()
    ok, msg = borrow_service.borrow_book(student_id, book_id)
    return _done(ok, msg)


@admin_only
def return_on_behalf_flow():
    print_header("Return on behalf of a user")
    student_id = ask("Student ID", validator.validate_student_id)
    if student_id is None:
        return _cancelled()
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return _cancelled()
    ok, msg = borrow_service.return_book(student_id, book_id)
    return _done(ok, msg)


# ---------------------------------------------------------------- statistics

@admin_only
def stats_summary_flow():
    print_header("System statistics")
    summary = stats_service.get_summary()
    if summary is None:
        return _done(False, "Statistics could not be loaded.")
    print(f"  Total books          : {summary['total_books']}")
    print(f"  Total users          : {summary['total_users']}")
    print(f"  Current loans        : {summary['active_loans']}")
    print(f"  Current reservations : {summary['active_reservations']}")
    print(f"  Copies (total/avail) : {summary['total_copies']} / {summary['available_copies']}")
    print("\n  Books with insufficient stock (fewer than 3 available):")
    print_table(summary["low_stock"], LOW_STOCK_COLUMNS)
    print("\n  Circulation frequency:")
    print_table(stats_service.get_circulation_frequency() or [], FREQUENCY_COLUMNS)
    pause()
    return None


@admin_only
def low_stock_flow():
    print_header("Books with insufficient stock")
    print_table(book_service.get_low_stock_books(), LOW_STOCK_COLUMNS)
    pause()
    return None


@admin_only
def frequency_flow():
    print_header("Circulation frequency")
    print_table(stats_service.get_circulation_frequency() or [], FREQUENCY_COLUMNS)
    pause()
    return None


@admin_only
def charts_flow():
    print_header("Generate statistical charts")
    paths = stats_service.generate_charts()
    if not paths:
        return _done(False, "No charts were generated (no data, or matplotlib is unavailable).")
    for path in paths:
        print(f"  Saved: {path}")
    return _done(True, f"{len(paths)} chart(s) saved to {FILE_PATHS['charts_dir']}.")


# ---------------------------------------------------------------- data & backup

@admin_only
def export_users_flow():
    path = data_io_service.export_users_csv()
    return _done(bool(path), f"Users exported to {path}." if path else "Export failed; see the log for details.")


@admin_only
def export_books_flow():
    path = data_io_service.export_books_json()
    return _done(bool(path), f"Books exported to {path}." if path else "Export failed; see the log for details.")


@admin_only
def import_books_flow():
    print_header("Import books")
    path = ask("Path to a .json or .csv file", _validate_path)
    if path is None:
        return _cancelled()
    ok, msg = data_io_service.import_books(path)
    return _done(ok, msg)


@admin_only
def import_users_flow():
    print_header("Import users")
    path = ask("Path to a .json or .csv file", _validate_path)
    if path is None:
        return _cancelled()
    ok, msg = data_io_service.import_users(path)
    return _done(ok, msg)


@admin_only
def backup_now_flow():
    path = backup_service.create_backup()
    return _done(bool(path), f"Backup created: {path}" if path else "Backup failed; see the log for details.")


@admin_only
def restore_flow():
    print_header("Restore from backup")
    backups = backup_service.list_backups()
    if not backups:
        return _done(False, "No backup files were found in data/backup.")
    for index, path in enumerate(backups, 1):
        print(f"  {index}. {os.path.basename(path)}")
    choice = ask(
        "Backup number",
        lambda v: (v.isdigit() and 1 <= int(v) <= len(backups), f"Enter a number from 1 to {len(backups)}."),
    )
    if choice is None:
        return _cancelled()
    if not confirm("This replaces the current database (a safety copy is made first). Continue?"):
        return _done(False, "Restore was not confirmed.")
    ok, msg = backup_service.restore_backup(backups[int(choice) - 1])
    return _done(ok, msg)


@admin_only
def list_backups_flow():
    print_header("Backups")
    for path in backup_service.list_backups():
        print(f"  {os.path.basename(path)}")
    if not backup_service.list_backups():
        print("  (no backups)")
    pause()
    return None


# ---------------------------------------------------------------- main menu & startup

def build_main_menu():
    return Menu("Main Menu - Library Management System", [
        MenuItem("Log in", login_flow, "l"),
        MenuItem("Register new account", register_flow, "r"),
        MenuItem("System information", show_system_info, "i"),
        MenuItem("Exit system", lambda: EXIT, "x"),
    ], allow_back=False, help_callback=show_help_menu)


def run_app() -> int:
    """Initialize the system, report database status and run the main menu."""
    ensure_directories()
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print_header("Library Management System")
    print(f"  Database mode : {mode}")
    print(f"  Database file : {db_manager.db_path}")
    if not init_database():
        print("  Database initialization: FAILED. Check the log for details.")
        return 1
    if not db_manager.test_connection():
        print("  Database connection: FAILED. Check the database file and permissions.")
        return 1
    print("  Database connection: OK")
    print("  Table structure:")
    try:
        for line in db_manager.describe_tables():
            print(f"    {line}")
    except DatabaseError:
        print("    (unable to read table structure)")

    backup_service.start_auto_backup()
    log_system_event("STARTUP", "Library management system started")
    try:
        build_main_menu().run()
    except Exception as exc:
        log_error("STARTUP", str(exc))
        print("  An unexpected error occurred. The system is shutting down safely.")
    finally:
        backup_service.stop_auto_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "Library management system stopped")
    print("Goodbye! The library system has exited.")
    return 0
