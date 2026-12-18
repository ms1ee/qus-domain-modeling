"""Multi-level command-line menus for the Library Management System."""
import functools
from dataclasses import dataclass
from typing import Callable

from config.database_mode import db_mode_manager
from config.settings import BORROW_LIMITS, FILE_PATHS, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_error
from utils.validators import validator
from ui.console import (
    CancelInput,
    ExitRequested,
    ask,
    ask_int,
    ask_password,
    confirm,
    pause,
    print_table,
    print_title,
    read_choice,
    show_result,
    INPUT_FORMAT_HELP,
)

USER_HEADERS = ["Student ID", "Name", "Role", "Contact", "Created"]
BOOK_HEADERS = ["Title", "Book ID", "Author", "Category", "Publisher", "Publish date",
                "Total", "Available", "Reserved"]
RECORD_HEADERS = ["Book ID", "Title", "Borrow date", "Due date", "Return date", "Status"]

FUNCTION_HELP = """
Function descriptions:
  Borrow      : borrow one copy of a book (limits: 5 books for users, 10 for administrators;
                max 2 copies of the same book; blocked when no copies are available).
  Return      : return a borrowed copy; the reservation queue is processed automatically.
  Reserve     : join the queue for a book that has no copies available.
  Query       : search books (fuzzy title, exact author/category/ID/publisher, multi-condition),
                view book status, and your circulation history.
  User mgmt   : (administrator) list, register, view, update, change permission, delete users.
  Book mgmt   : (administrator) add, update, delete (only without circulation records), search.
  Circulation : (administrator) borrow/return/reserve on behalf of students; view active loans.
  Statistics  : (administrator) overview, low-stock books (< 5 available), circulation
                frequency and PNG charts saved to data/charts.
  Data        : (administrator) export users (CSV) and books (JSON), import users/books
                (JSON or CSV), create and restore backups in data/backup.
"""

SHORTCUT_HELP = """
Shortcut keys:
  Global     : 0 = back to previous menu, h = help, q = quit the program.
  Main menu  : l = login, r = register, i = system information, ? = help.
  User menu  : o = borrow, e = return, v = reserve, y = query.
  Admin menu : u = user management, k = book management, c = circulation,
               s = statistics, d = data, r = regular user functions.
  Book menu  : a = add, u = update, d = delete, s = search, t = status, l = list.
  User admin : l = list, r = register, v = view, u = update, p = permission, d = delete.
  Any prompt : /cancel = abort the current operation, /help = input format help.
"""


@dataclass
class MenuItem:
    key: str
    shortcut: str
    label: str
    action: Callable[[], None]


def _run_action(action):
    try:
        action()
    except (ExitRequested, CancelInput) as exc:
        if isinstance(exc, ExitRequested):
            raise
        print("  Operation cancelled. Returning to the previous menu.")
    except DatabaseError as exc:
        print(f"  [ERROR] {exc}")
    except Exception as exc:  # keep the program running on unexpected errors
        log_error("menu_action", f"{type(exc).__name__}: {exc}")
        print("  [ERROR] An unexpected error occurred. The operation was not completed.")


def run_menu(title, items, back_label="Back"):
    """Display a menu until the user goes back (0) or quits (q)."""
    while True:
        print()
        print("=" * 64)
        print(f" {title}")
        print("=" * 64)
        for item in items:
            print(f"  [{item.key}] {item.label:<36} shortcut: {item.shortcut}")
        print(f"  [0] {back_label}    [h] Help    [q] Quit")
        choice = read_choice("Select an option")
        if choice in ("0", "back"):
            return
        if choice in ("h", "help"):
            help_menu()
            continue
        if choice in ("q", "quit", "exit"):
            raise ExitRequested()
        item = next((i for i in items if choice in (i.key, i.shortcut.lower())), None)
        if item is None:
            print("  [ERROR] Invalid option. Enter a number or shortcut, or 'h' for help.")
            continue
        _run_action(item.action)


def require_admin(func):
    """Permission check executed before every administrator operation."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_admin():
            print("  [DENIED] This function requires administrator privileges.")
            return None
        return func(*args, **kwargs)
    return wrapper


def _show(result):
    ok, message = result
    show_result(ok, message)


def _ask_validated(label, check, allow_empty=False):
    while True:
        value = ask(label, allow_empty=allow_empty)
        if not value:
            return ""
        ok, message = check(value)
        if ok:
            return value
        print(f"  [ERROR] {message}")


def _ask_student_id(label):
    user = auth_service.current_user
    own = user.student_id if user and not user.is_administrator else None
    hint = f" (Enter = {own})" if own else ""
    while True:
        value = ask(f"{label}{hint}", allow_empty=bool(own))
        if not value and own:
            return own
        ok, message = validator.validate_student_id(value)
        if ok:
            return value
        print(f"  [ERROR] {message}")


def _ask_new_password():
    while True:
        password = ask_password("Password (6-40 characters)")
        ok, message = validator.validate_password(password)
        if not ok:
            print(f"  [ERROR] {message}")
            continue
        repeat = ask_password("Confirm password")
        if repeat != password:
            print("  [ERROR] Passwords do not match. Please try again.")
            continue
        return password


def _book_row(book):
    return [book.book_name, book.book_id, book.auth, book.category or "-", book.publisher or "-",
            book.publish_time or "-", book.num_storage, book.num_can_borrow, book.num_booked]


def _record_row(record):
    if record["borrow_state"]:
        status = "OVERDUE" if record["overdue"] else "BORROWED"
    elif record["booking_state"]:
        status = f"RESERVED (queue #{record['booking_state']})"
    elif record["return_time"]:
        status = "RETURNED"
    else:
        status = "RESERVATION ENDED"
    return [record["book_id"], record["book_name"], record["borrow_time"], record["due_date"] or "-",
            record["return_time"] or "-", status]


def _user_row(user):
    return [user.student_id, user.name, user.role_label, user.tel or "-", user.create_time or "-"]


# ---------------------------------------------------------------- main menu

def main_menu():
    items = [
        MenuItem("1", "l", "Login", login_flow),
        MenuItem("2", "r", "Register new account", register_flow),
        MenuItem("3", "i", "System information", system_info),
        MenuItem("4", "?", "Help", help_menu),
    ]
    run_menu("LIBRARY MANAGEMENT SYSTEM - Main Menu", items, back_label="Exit")


def login_flow():
    student_id = ask("Student ID")
    password = ask_password("Password")
    ok, message = auth_service.login(student_id, password)
    if not ok:
        show_result(False, message)
        return
    show_result(True, message)
    try:
        if auth_service.current_user.is_administrator:
            run_menu("ADMINISTRATOR MENU", [
                MenuItem("1", "u", "User management", user_management_menu),
                MenuItem("2", "k", "Book management", book_management_menu),
                MenuItem("3", "c", "Circulation management", circulation_menu),
                MenuItem("4", "s", "System statistics", statistics_menu),
                MenuItem("5", "d", "Data import/export and backup", data_menu),
                MenuItem("6", "r", "Regular user functions", user_menu),
            ], back_label="Logout")
        else:
            user_menu()
    finally:
        auth_service.logout()


def register_flow():
    student_id = _ask_validated("Student ID (letters/digits, max 20)", validator.validate_student_id)
    name = _ask_validated("Name (1-20 characters)", validator.validate_name)
    password = _ask_new_password()
    tel = _ask_validated("Contact (optional: phone/email)", validator.validate_tel, allow_empty=True)
    _show(user_service.register_user(student_id, name, password, tel or None))


def system_info():
    print_title("SYSTEM INFORMATION")
    connected = db_manager.test_connection()
    print(f"  Database mode  : {db_mode_manager.mode}")
    print(f"  Database file  : {db_manager.db_path}")
    print(f"  Connection     : {'OK' if connected else 'FAILED'}")
    print(f"  Log directory  : {FILE_PATHS['log_dir']}")
    print(f"  Chart directory: {FILE_PATHS['chart_dir']}")
    print(f"  Backup directory: {FILE_PATHS['backup_dir']}")
    print(f"  Loan period    : {LOAN_PERIOD_DAYS} days; limits: users {BORROW_LIMITS['user']}, "
          f"administrators {BORROW_LIMITS['admin']}")
    for table in ("user", "book", "user_book"):
        columns = db_manager.execute_query(f"PRAGMA table_info({table})")
        print(f"  Table '{table}': " + ", ".join(f"{c['name']} ({c['type']})" for c in columns))
    overview = stats_service.get_overview()
    print(f"  Registered users: {overview['total_users']}, books: {overview['total_books']}")
    pause()


# ---------------------------------------------------------------- regular user

def user_menu():
    user = auth_service.current_user
    name = user.name if user else "Guest"
    items = [
        MenuItem("1", "o", "Borrow a book", borrow_flow),
        MenuItem("2", "e", "Return a book", return_flow),
        MenuItem("3", "v", "Reserve a book", reserve_flow),
        MenuItem("4", "y", "Query (search, status, history)", query_menu),
    ]
    run_menu(f"USER MENU - {name}", items, back_label="Back")


def borrow_flow():
    student_id = _ask_student_id("Borrower student ID")
    book_id = _ask_validated("Book ID", validator.validate_book_id)
    _show(borrow_service.borrow_book(student_id, book_id))


def return_flow():
    student_id = _ask_student_id("Borrower student ID")
    book_id = _ask_validated("Book ID", validator.validate_book_id)
    _show(borrow_service.return_book(student_id, book_id))


def reserve_flow():
    student_id = _ask_student_id("Student ID")
    book_id = _ask_validated("Book ID", validator.validate_book_id)
    _show(borrow_service.reserve_book(student_id, book_id))


def query_menu():
    items = [
        MenuItem("1", "s", "Search books", search_books_flow),
        MenuItem("2", "t", "Book status and circulation", book_status_flow),
        MenuItem("3", "m", "My circulation history", history_flow),
    ]
    run_menu("QUERY MENU", items)


def search_books_flow():
    print("  Enter one or more conditions; leave blank to skip. At least one is required.")
    title = ask("Title keyword (fuzzy match)", allow_empty=True)
    author = ask("Author (exact match)", allow_empty=True)
    category = ask("Category (exact match)", allow_empty=True)
    book_id = ask("Book ID (exact match)", allow_empty=True)
    publisher = ask("Publisher (exact match)", allow_empty=True)
    if not any([title, author, category, book_id, publisher]):
        show_result(False, "Please enter at least one search condition.")
        return
    books = book_service.search_books(title or None, author or None, category or None,
                                      book_id or None, publisher or None)
    print_title(f"SEARCH RESULTS ({len(books)})")
    print_table(BOOK_HEADERS, [_book_row(b) for b in books])
    pause()


def book_status_flow():
    book_id = _ask_validated("Book ID", validator.validate_book_id)
    status = borrow_service.get_book_status(book_id)
    if status is None:
        show_result(False, "Book not found.")
        return
    book = status["book"]
    print_title(f"BOOK STATUS - {book.book_id}")
    print_table(BOOK_HEADERS, [_book_row(book)])
    print("  Current loans:")
    print_table(["Student ID", "Name", "Borrow date", "Due date", "Status"],
                [[r["student_id"], r["user_name"], r["borrow_time"], r["due_date"],
                  "OVERDUE" if r["overdue"] else "BORROWED"] for r in status["active"]])
    print("  Reservation queue:")
    print_table(["Queue #", "Student ID", "Name", "Reserved on"],
                [[r["booking_state"], r["student_id"], r["user_name"], r["borrow_time"]]
                 for r in sorted(status["reservations"], key=lambda r: r["booking_state"])])
    print(f"  Past circulation records: {len(status['history'])}")
    pause()


def history_flow():
    student_id = _ask_student_id("Student ID")
    history = borrow_service.get_user_history(student_id)
    print_title(f"CIRCULATION HISTORY - {student_id}")
    print("  Currently borrowed:")
    print_table(RECORD_HEADERS, [_record_row(r) for r in history["borrowed"]])
    print("  Reservations:")
    print_table(RECORD_HEADERS, [_record_row(r) for r in history["reservations"]])
    print("  Past records:")
    print_table(RECORD_HEADERS, [_record_row(r) for r in history["past"]])
    pause()


# ---------------------------------------------------------------- administrator

@require_admin
def user_management_menu():
    items = [
        MenuItem("1", "l", "List all users", list_users_flow),
        MenuItem("2", "r", "Register a user", register_flow),
        MenuItem("3", "v", "View user details", view_user_flow),
        MenuItem("4", "u", "Update user information", update_user_flow),
        MenuItem("5", "p", "Change permission level", set_permission_flow),
        MenuItem("6", "d", "Delete user", delete_user_flow),
    ]
    run_menu("USER MANAGEMENT", items)


def list_users_flow():
    users = user_service.get_all_users()
    print_title(f"REGISTERED USERS ({len(users)})")
    print_table(USER_HEADERS, [_user_row(u) for u in users])
    pause()


def view_user_flow():
    student_id = _ask_validated("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        show_result(False, "User not found.")
        return
    active = borrow_service.get_user_history(student_id)["borrowed"]
    print_title(f"USER DETAILS - {student_id}")
    print_table(USER_HEADERS, [_user_row(user)])
    print(f"  Currently borrowed books: {len(active)}")
    pause()


def update_user_flow():
    student_id = _ask_validated("Student ID to update", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        show_result(False, "User not found.")
        return
    print(f"  Current name: {user.name}; contact: {user.tel or '-'}")
    print("  Leave a field blank to keep its current value.")
    name = ask("New name", allow_empty=True)
    tel = ask("New contact ('-' to clear)", allow_empty=True)
    password = ask_password("New password", allow_empty=True)
    kwargs = {}
    if name:
        kwargs["name"] = name
    if tel == "-":
        kwargs["tel"] = ""
    elif tel:
        kwargs["tel"] = tel
    if password:
        kwargs["password"] = password
    if not kwargs:
        show_result(False, "No changes were made.")
        return
    _show(user_service.update_user(student_id, **kwargs))


def set_permission_flow():
    student_id = _ask_validated("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        show_result(False, "User not found.")
        return
    print(f"  Current role: {user.role_label}")
    role = ask("New role (1 = Regular user, 2 = Administrator)")
    if role not in ("1", "2"):
        show_result(False, "Invalid choice.")
        return
    make_admin = role == "2"
    target = "Administrator" if make_admin else "Regular user"
    if confirm(f"Change the role of {student_id} to {target}?"):
        _show(user_service.set_admin_flag(student_id, make_admin))


def delete_user_flow():
    student_id = _ask_validated("Student ID to delete", validator.validate_student_id)
    current = auth_service.current_user
    if current and current.student_id == student_id:
        show_result(False, "You cannot delete the account you are logged in with.")
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        show_result(False, "User not found.")
        return
    if confirm(f"Delete user {user.name} ({student_id}) and all their circulation history? This cannot be undone"):
        _show(user_service.delete_user(student_id))
    else:
        show_result(False, "Deletion cancelled.")


@require_admin
def book_management_menu():
    items = [
        MenuItem("1", "a", "Add a book", add_book_flow),
        MenuItem("2", "u", "Update book information", update_book_flow),
        MenuItem("3", "d", "Delete a book", delete_book_flow),
        MenuItem("4", "s", "Search books", search_books_flow),
        MenuItem("5", "t", "Book status", book_status_flow),
        MenuItem("6", "l", "List all books", list_books_flow),
    ]
    run_menu("BOOK MANAGEMENT", items)


def add_book_flow():
    name = _ask_validated("Book title (1-30 characters)", lambda v: validator.validate_text(v, "Book title", 30))
    book_id = _ask_validated("Book ID (letters, digits, hyphen)", validator.validate_book_id)
    author = _ask_validated("Author (1-20 characters)", lambda v: validator.validate_text(v, "Author", 20))
    category = _ask_validated("Category (optional, max 10)",
                              lambda v: validator.validate_text(v, "Category", 10, required=False),
                              allow_empty=True)
    publisher = _ask_validated("Publisher (optional, max 30)",
                               lambda v: validator.validate_text(v, "Publisher", 30, required=False),
                               allow_empty=True)
    publish_time = _ask_validated("Publication date YYYY-MM-DD (optional)", validator.validate_date,
                                  allow_empty=True)
    stock = ask_int("Stock quantity (blank = 0)", allow_empty=True)
    _show(book_service.add_book(name, book_id, author, category or None, publisher or None,
                                publish_time or None, stock or 0))


def update_book_flow():
    book_id = _ask_validated("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        show_result(False, "Book not found.")
        return
    print_table(BOOK_HEADERS, [_book_row(book)])
    print("  Leave a field blank to keep its current value.")
    changes = {}
    fields = [
        ("Title", "book_name", book.book_name),
        ("Author", "auth", book.auth),
        ("Category", "category", book.category),
        ("Publisher", "publisher", book.publisher),
        ("Publication date (YYYY-MM-DD)", "publish_time", book.publish_time),
    ]
    for label, key, current in fields:
        value = ask(f"New {label} (current: {current or '-'})", allow_empty=True)
        if value:
            changes[key] = value
    quantity = ask_int(f"New stock quantity (current: {book.num_storage})", allow_empty=True)
    if quantity is not None:
        changes["num_storage"] = quantity
    if not changes:
        show_result(False, "No changes were made.")
        return
    _show(book_service.update_book(book_id, **changes))


def delete_book_flow():
    book_id = _ask_validated("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        show_result(False, "Book not found.")
        return
    print_table(BOOK_HEADERS, [_book_row(book)])
    if confirm(f"Delete '{book.book_name}' ({book.book_id})? This cannot be undone"):
        _show(book_service.delete_book(book_id))
    else:
        show_result(False, "Deletion cancelled.")


def list_books_flow():
    books = book_service.get_all_books()
    print_title(f"ALL BOOKS ({len(books)})")
    print_table(BOOK_HEADERS, [_book_row(b) for b in books])
    pause()


@require_admin
def circulation_menu():
    items = [
        MenuItem("1", "o", "Borrow on behalf of a student", borrow_flow),
        MenuItem("2", "e", "Return a book", return_flow),
        MenuItem("3", "v", "Reserve a book", reserve_flow),
        MenuItem("4", "a", "View active loans", active_loans_flow),
    ]
    run_menu("CIRCULATION MANAGEMENT", items)


def active_loans_flow():
    loans = borrow_service.get_all_active_loans()
    print_title(f"ACTIVE LOANS ({len(loans)})")
    print_table(["Student ID", "Name", "Book ID", "Title", "Borrow date", "Due date", "Status"],
                [[r["student_id"], r["user_name"], r["book_id"], r["book_name"], r["borrow_time"],
                  r["due_date"], "OVERDUE" if r["overdue"] else "OK"] for r in loans])
    pause()


@require_admin
def statistics_menu():
    items = [
        MenuItem("1", "o", "System overview", overview_flow),
        MenuItem("2", "w", "Low-stock books", low_stock_flow),
        MenuItem("3", "f", "Circulation frequency", frequency_flow),
        MenuItem("4", "c", "Generate statistical charts", charts_flow),
    ]
    run_menu("SYSTEM STATISTICS", items)


def overview_flow():
    overview = stats_service.get_overview()
    print_title("SYSTEM OVERVIEW")
    print(f"  Total books           : {overview['total_books']}")
    print(f"  Total copies          : {overview['total_copies']}")
    print(f"  Available copies      : {overview['available_copies']}")
    print(f"  Total users           : {overview['total_users']}")
    print(f"  Current loans         : {overview['active_loans']}")
    print(f"  Current reservations  : {overview['reservations']}")
    pause()


def low_stock_flow():
    rows = stats_service.get_low_stock_books()
    print_title("BOOKS WITH INSUFFICIENT STOCK")
    print_table(["Title", "Book ID", "Current stock", "Total copies"],
                [[r["BookName"], r["BookId"], r["CurrentStock"], r["NumStorage"]] for r in rows])
    pause()


def frequency_flow():
    rows = stats_service.get_circulation_frequency()
    print_title("CIRCULATION FREQUENCY")
    print_table(["Title", "Book ID", "Times circulated"],
                [[r["BookName"], r["BookId"], r["Frequency"]] for r in rows])
    pause()


def charts_flow():
    paths = stats_service.generate_charts()
    if not paths:
        show_result(False, "No chart data available yet.")
        return
    for path in paths:
        show_result(True, f"Chart saved: {path}")


@require_admin
def data_menu():
    items = [
        MenuItem("1", "u", "Export users (CSV)", export_users_flow),
        MenuItem("2", "b", "Export books (JSON)", export_books_flow),
        MenuItem("3", "i", "Import users (JSON/CSV)", import_users_flow),
        MenuItem("4", "m", "Import books (JSON/CSV)", import_books_flow),
        MenuItem("5", "k", "Create backup now", backup_flow),
        MenuItem("6", "r", "Restore from backup", restore_flow),
    ]
    run_menu("DATA MANAGEMENT", items)


def export_users_flow():
    _show(data_io_service.export_users_csv())


def export_books_flow():
    _show(data_io_service.export_books_json())


def import_users_flow():
    path = ask("Path to user file (.json or .csv)")
    _show(data_io_service.import_users(path))


def import_books_flow():
    path = ask("Path to book file (.json or .csv)")
    _show(data_io_service.import_books(path))


def backup_flow():
    path = backup_service.create_backup()
    if path:
        show_result(True, f"Backup created: {path}")
    else:
        show_result(False, "Backup failed. See logs/system.log for details.")


def restore_flow():
    backups = backup_service.list_backups()
    if backups:
        print("  Available backups:")
        for index, path in enumerate(backups, start=1):
            print(f"    [{index}] {path}")
    choice = ask("Backup number or full file path")
    path = choice
    if choice.isdigit() and backups and 1 <= int(choice) <= len(backups):
        path = backups[int(choice) - 1]
    if not confirm("Restoring overwrites the current database. Continue?"):
        show_result(False, "Restore cancelled.")
        return
    if backup_service.restore_backup(path):
        show_result(True, f"Database restored from {path}.")
    else:
        show_result(False, "Restore failed: file missing, invalid, or not accessible.")


# ---------------------------------------------------------------- help

def help_menu():
    items = [
        MenuItem("1", "i", "Input format instructions", _show_input_help),
        MenuItem("2", "f", "Function descriptions", _show_function_help),
        MenuItem("3", "k", "Shortcut keys", _show_shortcut_help),
    ]
    run_menu("HELP", items)


def _show_input_help():
    print(INPUT_FORMAT_HELP)
    pause()


def _show_function_help():
    print(FUNCTION_HELP)
    pause()


def _show_shortcut_help():
    print(SHORTCUT_HELP)
    pause()
