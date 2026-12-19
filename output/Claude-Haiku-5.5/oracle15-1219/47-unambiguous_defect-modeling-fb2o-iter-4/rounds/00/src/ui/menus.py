"""Command-line interface: multi-level menus, input handling and all menu actions."""
import functools
import getpass

from config.database_mode import db_mode_manager
from config.settings import (
    APP_NAME,
    APP_VERSION,
    BORROW_LIMITS,
    FILE_PATHS,
    LOAN_PERIOD_DAYS,
    LOW_STOCK_THRESHOLD,
)
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.io_service import io_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.backup import backup_manager
from utils.chart_generator import chart_generator
from utils.database import db_manager
from utils.logger import log_error
from utils.validators import validator

CANCEL_TOKEN = "/cancel"
STOP_RESULTS = ("exit", "logout")
BOOK_COLUMNS = ["BookId", "BookName", "Auth", "Category", "Publisher", "PublishTime",
                "NumStorage", "NumCanBorrow", "NumBookinged"]


class SessionEnded(Exception):
    """Raised when the input stream closes or the user interrupts the program."""


class CancelInput(Exception):
    """Raised when the user types the cancel token at a prompt."""


class MenuItem:
    """One selectable menu entry with a shortcut key."""

    def __init__(self, key, label, action):
        self.key = key
        self.label = label
        self.action = action


# ----------------------------------------------------------------- input helpers

def ask(prompt):
    try:
        text = input(prompt)
    except EOFError:
        raise SessionEnded()
    except KeyboardInterrupt:
        print()
        raise SessionEnded()
    text = text.strip()
    if text.lower() == CANCEL_TOKEN:
        raise CancelInput()
    return text


def ask_password(prompt):
    try:
        return getpass.getpass(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        raise SessionEnded()
    except Exception:  # no terminal available: fall back to plain input
        return ask(prompt)


def ask_valid(prompt, check, optional=False):
    """Prompt until the value passes check(value) -> (bool, str). Empty optional input returns ''."""
    while True:
        value = ask(prompt)
        if value == "" and optional:
            return ""
        valid, error = check(value)
        if valid:
            return value
        print(f"  ! {error} Please try again, or type {CANCEL_TOKEN} to cancel.")


def ask_new_password(prompt="New password: "):
    while True:
        password = ask_password(prompt)
        valid, error = validator.validate_password(password)
        if valid:
            return password
        print(f"  ! {error}")


def confirm(message):
    answer = ask(f"{message} Type 'yes' to confirm, anything else to cancel: ").lower()
    return answer in ("y", "yes")


def print_header(title):
    print("\n" + "=" * 64)
    print(f"  {title}")
    print("=" * 64)


def print_rows(rows, columns):
    if not rows:
        print("  (no records found)")
        return
    widths = {}
    for column in columns:
        values = ["" if row.get(column) is None else str(row.get(column)) for row in rows]
        widths[column] = min(max([len(column)] + [len(value) for value in values]), 30)
    print("  " + " | ".join(column.ljust(widths[column]) for column in columns))
    print("  " + "-+-".join("-" * widths[column] for column in columns))
    for row in rows:
        cells = []
        for column in columns:
            text = "" if row.get(column) is None else str(row.get(column))
            if len(text) > 30:
                text = text[:27] + "..."
            cells.append(text.ljust(widths[column]))
        print("  " + " | ".join(cells))


def run_menu(title, items, allow_back=True):
    """Display a menu and dispatch selections by number or shortcut key.

    Returns None when the user goes back, or "exit"/"logout" to propagate upward.
    """
    while True:
        print_header(title)
        for number, item in enumerate(items, start=1):
            print(f"  {number}. {item.label}  [{item.key}]")
        if allow_back:
            print("  0. Back  [back]")
        try:
            choice = ask("Select an option (number or shortcut key): ").lower()
        except CancelInput:
            return None
        if allow_back and choice in ("0", "back"):
            return None
        selected = None
        if choice.isdigit():
            index = int(choice)
            if 1 <= index <= len(items):
                selected = items[index - 1]
        else:
            selected = next((item for item in items if item.key == choice), None)
        if selected is None:
            print("  Invalid option. Please try again.")
            continue
        try:
            result = selected.action()
        except CancelInput:
            print("  Operation cancelled.")
            continue
        except SessionEnded:
            raise
        except Exception as exc:  # keep the program running on unexpected errors
            log_error("menu", f"{selected.label}: {exc}")
            print("  An unexpected error occurred. The operation was aborted.")
            continue
        if result in STOP_RESULTS:
            return result


def login_required(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_logged_in():
            print("  Please log in first.")
            return None
        return func(*args, **kwargs)
    return wrapper


def admin_only(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_admin():
            print("  Administrator privileges are required for this operation.")
            return None
        return func(*args, **kwargs)
    return wrapper


def _current_id():
    return auth_service.current_user["StudentId"]


def _check_level(value):
    if value in ("0", "1"):
        return True, ""
    return False, "Enter 0 (regular user) or 1 (administrator)."


# ----------------------------------------------------------------- main menu

def run_main_menu():
    items = [
        MenuItem("l", "Log in", login_action),
        MenuItem("r", "Register a new account", register_action),
        MenuItem("i", "System information", system_info_action),
        MenuItem("h", "Help", help_menu),
        MenuItem("q", "Exit system", exit_action),
    ]
    while True:
        result = run_menu(f"{APP_NAME} v{APP_VERSION} - Main Menu", items, allow_back=False)
        if result == "exit":
            print("Goodbye!")
            return


def exit_action():
    return "exit"


def logout_action():
    auth_service.logout()
    print("  You have been logged out.")
    return "logout"


def login_action():
    student_id = ask("Student ID: ")
    password = ask_password("Password: ")
    ok, message = auth_service.login(student_id, password)
    print(f"  {message}")
    if not ok:
        return None
    if auth_service.is_admin():
        result = run_admin_menu()
    else:
        result = run_user_menu(allow_back=False)
    if result not in STOP_RESULTS:
        auth_service.logout()
        return "logout"
    return result


def collect_registration_fields():
    student_id = ask_valid("Student ID (4-10 letters/digits): ", validator.validate_student_id)
    name = ask_valid("Name (1-20 characters): ", validator.validate_name)
    while True:
        password = ask_new_password("Password (6-20 characters): ")
        repeat = ask_password("Confirm password: ")
        if password == repeat:
            break
        print("  ! Passwords do not match. Please try again.")
    tel = ask_valid("Contact phone or e-mail (optional, Enter to skip): ", validator.validate_tel, optional=True)
    return student_id, name, password, tel


def register_action():
    print_header("Register a New Account")
    student_id, name, password, tel = collect_registration_fields()
    _, message = user_service.register_user(student_id, name, password, tel or None)
    print(f"  {message}")
    return None


def system_info_action():
    print_header("System Information")
    print(f"  Application    : {APP_NAME} v{APP_VERSION}")
    print(f"  Database mode  : {db_mode_manager.current_mode or 'unknown'}")
    print(f"  Database file  : {db_manager.db_path}")
    print(f"  Connection     : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"  Log file       : {FILE_PATHS['log_file']}")
    for table in ("user", "book", "user_book"):
        print(f"\n  Table '{table}' structure:")
        for column in db_manager.table_structure(table):
            pk = " PRIMARY KEY" if column.get("pk") else ""
            print(f"    - {column['name']:<14} {column['type']}{pk}")
    return None


# ----------------------------------------------------------------- help

INPUT_FORMAT_HELP = """
  Student ID        : 4-10 characters, letters and digits only (e.g. S2024001)
  Password          : 6-20 characters
  Name              : 1-20 characters
  Contact           : optional phone number (digits, + - ( ) allowed) or e-mail address
  Book ID           : 1-30 characters, letters, digits and hyphens (ISBN recommended)
  Book title        : 1-30 characters
  Author            : 1-20 characters
  Category          : optional, up to 10 characters
  Publisher         : optional, up to 30 characters
  Publication date  : optional, YYYY-MM-DD (e.g. 2021-09-01)
  Stock quantity    : non-negative whole number
  Menu selection    : type the number or the shortcut key shown in brackets
  Cancel            : type /cancel at any prompt to abandon the current operation
"""

FUNCTION_HELP = f"""
  Regular users:
    Borrow      - borrow an available book (max {BORROW_LIMITS['user']} books at a time)
    Return      - return a borrowed book; the reservation queue is notified
    Reserve     - join the queue for a book that is out of stock
    Cancel      - leave the reservation queue
    Search      - search by title (partial), author, category, book ID, publisher
    Book status - view book details, current loans and the reservation queue
    History     - view current loans (with due dates), reservations and past records
  Administrators (additionally):
    User management       - list, register, update, delete users; change privilege levels
    Book management       - add, list, search, update and delete books
    Circulation           - view all active loans; borrow/return on behalf of a user
    Statistics            - totals, low-stock books, circulation ranking, PNG charts
    Data                  - export users (CSV) and books (JSON); import JSON/CSV files;
                            create, list and restore database backups
  Loan period: {LOAN_PERIOD_DAYS} days. Books with fewer than {LOW_STOCK_THRESHOLD} copies available
  are listed as low stock.
"""

SHORTCUT_HELP = """
  Every menu entry shows a shortcut key in square brackets, e.g. [b] for Borrow.
  Type the shortcut key or the entry number, then press Enter.
  0 or 'back' returns to the previous menu (not available on the top-level menu).
  /cancel cancels the current input prompt.
  Main menu: l = log in, r = register, i = system information, h = help, q = quit.
"""


def help_input_formats():
    print_header("Help - Input Format Instructions")
    print(INPUT_FORMAT_HELP)
    return None


def help_functions():
    print_header("Help - Function Descriptions")
    print(FUNCTION_HELP)
    return None


def help_shortcuts():
    print_header("Help - Shortcut Keys")
    print(SHORTCUT_HELP)
    return None


def help_menu():
    items = [
        MenuItem("i", "Input format instructions", help_input_formats),
        MenuItem("f", "Function descriptions", help_functions),
        MenuItem("k", "Shortcut key prompts", help_shortcuts),
    ]
    run_menu("Help", items)
    return None


# ----------------------------------------------------------------- user menu (regular users)

def run_user_menu(allow_back=True):
    if not auth_service.is_logged_in():
        print("  Please log in first.")
        return None
    name = auth_service.current_user.get("Name", "")
    items = [
        MenuItem("b", "Borrow a book", borrow_action),
        MenuItem("r", "Return a book", return_action),
        MenuItem("v", "Reserve a book (queue)", reserve_action),
        MenuItem("c", "Cancel a reservation", cancel_reservation_action),
        MenuItem("s", "Search books", search_action),
        MenuItem("t", "View book status", book_status_action),
        MenuItem("m", "My circulation history", my_history_action),
        MenuItem("h", "Help", help_menu),
        MenuItem("o", "Log out", logout_action),
    ]
    return run_menu(f"User Menu - {name}", items, allow_back=allow_back)


@login_required
def borrow_action():
    book_id = ask_valid("Book ID to borrow: ", validator.validate_book_id)
    _, message = borrow_service.borrow_book(_current_id(), book_id)
    print(f"  {message}")


@login_required
def return_action():
    book_id = ask_valid("Book ID to return: ", validator.validate_book_id)
    _, message = borrow_service.return_book(_current_id(), book_id)
    print(f"  {message}")


@login_required
def reserve_action():
    book_id = ask_valid("Book ID to reserve: ", validator.validate_book_id)
    _, message = borrow_service.reserve_book(_current_id(), book_id)
    print(f"  {message}")


@login_required
def cancel_reservation_action():
    book_id = ask_valid("Book ID of the reservation to cancel: ", validator.validate_book_id)
    _, message = borrow_service.cancel_reservation(_current_id(), book_id)
    print(f"  {message}")


@login_required
def search_action():
    print_header("Book Search (leave a field empty to skip it)")
    title = ask_valid("Title keyword (partial match): ", validator.validate_keyword, optional=True)
    author = ask_valid("Author (exact match): ", validator.validate_author, optional=True)
    category = ask_valid("Category (exact match): ", validator.validate_category, optional=True)
    book_id = ask_valid("Book ID (exact match): ", validator.validate_book_id, optional=True)
    publisher = ask_valid("Publisher (exact match): ", validator.validate_publisher, optional=True)
    if not any([title, author, category, book_id, publisher]):
        print("  Please enter at least one search criterion.")
        return
    rows = book_service.search_books(title=title or None, author=author or None, category=category or None,
                                     book_id=book_id or None, publisher=publisher or None)
    print(f"  Found {len(rows)} book(s).")
    print_rows(rows, BOOK_COLUMNS)


@login_required
def book_status_action():
    book_id = ask_valid("Book ID: ", validator.validate_book_id)
    status = book_service.get_book_status(book_id)
    if status is None:
        print("  Book not found.")
        return
    book = status["book"]
    print_header(f"Book Status - {book['BookName']}")
    for label, key in (("Book ID", "BookId"), ("Title", "BookName"), ("Author", "Auth"),
                       ("Category", "Category"), ("Publisher", "Publisher"),
                       ("Publication date", "PublishTime"), ("Total copies", "NumStorage"),
                       ("Available now", "NumCanBorrow"), ("Reservations", "NumBookinged")):
        value = book.get(key)
        print(f"  {label:<17}: {'' if value is None else value}")
    print("\n  Current loans:")
    print_rows(status["loans"], ["StudentId", "BorrowTime"])
    print("\n  Reservation queue:")
    print_rows(status["reservations"], ["QueuePosition", "StudentId"])


@login_required
def my_history_action():
    data = borrow_service.get_user_circulation(_current_id())
    print_header("Currently Borrowed")
    print_rows(data["borrowed"], ["BookId", "BookName", "BorrowTime", "DueDate", "Overdue"])
    print_header("Reservations")
    print_rows(data["reserved"], ["BookId", "BookName", "BookingState"])
    print_header("Past Records (returned)")
    print_rows(data["history"], ["BookId", "BookName", "BorrowTime", "ReturnTime"])


# ----------------------------------------------------------------- admin menu

def run_admin_menu():
    if not auth_service.is_admin():
        print("  Administrator privileges are required.")
        return None
    name = auth_service.current_user.get("Name", "")
    items = [
        MenuItem("u", "User management", user_management_menu),
        MenuItem("k", "Book management", book_management_menu),
        MenuItem("c", "Circulation management", circulation_menu),
        MenuItem("s", "System statistics", statistics_menu),
        MenuItem("d", "Data import/export and backup", data_menu),
        MenuItem("f", "Regular user functions", run_user_menu),
        MenuItem("h", "Help", help_menu),
        MenuItem("o", "Log out", logout_action),
    ]
    return run_menu(f"Administrator Menu - {name}", items, allow_back=False)


def user_management_menu():
    if not auth_service.is_admin():
        print("  Administrator privileges are required.")
        return None
    items = [
        MenuItem("l", "List all users", list_users_action),
        MenuItem("a", "Register a new user", add_user_action),
        MenuItem("e", "Update user information", update_user_action),
        MenuItem("x", "Delete user account", delete_user_action),
        MenuItem("p", "Change user privilege level", change_privilege_action),
    ]
    return run_menu("User Management", items)


@admin_only
def list_users_action():
    print_rows(user_service.get_all_users(),
               ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"])


@admin_only
def add_user_action():
    print_header("Register a New User")
    student_id, name, password, tel = collect_registration_fields()
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    print(f"  {message}")
    if ok and ask("  Grant administrator rights to this account? (y/n): ").lower() in ("y", "yes"):
        _, message = user_service.set_admin(student_id, True)
        print(f"  {message}")


@admin_only
def update_user_action():
    student_id = ask_valid("Student ID of the user to update: ", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("  User not found.")
        return
    print(f"  Current name: {user['Name']}   contact: {user.get('tel') or '-'}")
    name = ask_valid("New name (Enter to keep): ", validator.validate_name, optional=True)
    password = None
    if ask("  Change the password? (y/n): ").lower() in ("y", "yes"):
        password = ask_new_password()
    tel = ask_valid("New contact (Enter to keep): ", validator.validate_tel, optional=True)
    _, message = user_service.update_user(student_id, name=name or None, password=password, tel=tel or None)
    print(f"  {message}")


@admin_only
def delete_user_action():
    student_id = ask_valid("Student ID of the user to delete: ", validator.validate_student_id)
    if student_id == _current_id():
        print("  You cannot delete your own account.")
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("  User not found.")
        return
    if not confirm(f"Delete user {student_id} ({user['Name']}) and their circulation records?"):
        print("  Deletion cancelled.")
        return
    _, message = user_service.delete_user(student_id)
    print(f"  {message}")


@admin_only
def change_privilege_action():
    student_id = ask_valid("Student ID of the user: ", validator.validate_student_id)
    if student_id == _current_id():
        print("  You cannot change your own privilege level.")
        return
    if user_service.get_user_by_id(student_id) is None:
        print("  User not found.")
        return
    level = ask_valid("New level (1 = administrator, 0 = regular user): ", _check_level)
    _, message = user_service.set_admin(student_id, level == "1")
    print(f"  {message}")


def book_management_menu():
    if not auth_service.is_admin():
        print("  Administrator privileges are required.")
        return None
    items = [
        MenuItem("a", "Add a book", add_book_action),
        MenuItem("l", "List all books", list_books_action),
        MenuItem("s", "Search books", search_action),
        MenuItem("t", "View book status", book_status_action),
        MenuItem("u", "Update book information", update_book_action),
        MenuItem("d", "Delete a book", delete_book_action),
    ]
    return run_menu("Book Management", items)


@admin_only
def add_book_action():
    print_header("Add a New Book")
    title = ask_valid("Book title (1-30 characters): ", validator.validate_book_title)
    book_id = ask_valid("Book ID / ISBN (letters, digits, hyphens): ", validator.validate_book_id)
    if book_service.get_book_by_id(book_id) is not None:
        print(f"  Book ID '{book_id}' already exists. Use 'Update book information' instead.")
        return
    author = ask_valid("Author (1-20 characters): ", validator.validate_author)
    category = ask_valid("Category (optional, up to 10): ", validator.validate_category, optional=True)
    publisher = ask_valid("Publisher (optional, up to 30): ", validator.validate_publisher, optional=True)
    publish_time = ask_valid("Publication date (YYYY-MM-DD, optional): ", validator.validate_date, optional=True)
    stock = ask_valid("Stock quantity (non-negative integer, Enter for 0): ",
                      lambda v: validator.validate_stock(v or "0"), optional=True)
    _, message = book_service.add_book(title, book_id, author, category or None, publisher or None,
                                       publish_time or None, int(stock or 0))
    print(f"  {message}")


@admin_only
def list_books_action():
    print_rows(book_service.get_all_books(), BOOK_COLUMNS)


@admin_only
def update_book_action():
    book_id = ask_valid("Book ID to update: ", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  Book not found.")
        return
    print(f"  Current: '{book['BookName']}' by {book['Auth']}, stock {book['NumStorage']}, "
          f"available {book['NumCanBorrow']}")
    title = ask_valid("New title (Enter to keep): ", validator.validate_book_title, optional=True)
    author = ask_valid("New author (Enter to keep): ", validator.validate_author, optional=True)
    category = ask_valid("New category (Enter to keep): ", validator.validate_category, optional=True)
    publisher = ask_valid("New publisher (Enter to keep): ", validator.validate_publisher, optional=True)
    publish_time = ask_valid("New publication date (Enter to keep): ", validator.validate_date, optional=True)
    stock = ask_valid("New stock quantity (Enter to keep): ", validator.validate_stock, optional=True)
    _, message = book_service.update_book(
        book_id,
        book_name=title or None,
        auth=author or None,
        category=category or None,
        publisher=publisher or None,
        publish_time=publish_time or None,
        num_storage=stock or None,
    )
    print(f"  {message}")


@admin_only
def delete_book_action():
    book_id = ask_valid("Book ID to delete: ", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  Book not found.")
        return
    if not confirm(f"Delete book '{book['BookName']}' ({book_id})?"):
        print("  Deletion cancelled.")
        return
    _, message = book_service.delete_book(book_id)
    print(f"  {message}")


def circulation_menu():
    if not auth_service.is_admin():
        print("  Administrator privileges are required.")
        return None
    items = [
        MenuItem("l", "List active loans", active_loans_action),
        MenuItem("b", "Borrow a book for a user", admin_borrow_action),
        MenuItem("r", "Return a book for a user", admin_return_action),
    ]
    return run_menu("Circulation Management", items)


@admin_only
def active_loans_action():
    rows = borrow_service.get_active_loans()
    print(f"  Active loans: {len(rows)}")
    print_rows(rows, ["StudentId", "BookId", "BookName", "BorrowTime", "DueDate", "Overdue"])


@admin_only
def admin_borrow_action():
    student_id = ask_valid("Student ID: ", validator.validate_student_id)
    book_id = ask_valid("Book ID: ", validator.validate_book_id)
    _, message = borrow_service.borrow_book(student_id, book_id)
    print(f"  {message}")


@admin_only
def admin_return_action():
    student_id = ask_valid("Student ID: ", validator.validate_student_id)
    book_id = ask_valid("Book ID: ", validator.validate_book_id)
    _, message = borrow_service.return_book(student_id, book_id)
    print(f"  {message}")


def statistics_menu():
    if not auth_service.is_admin():
        print("  Administrator privileges are required.")
        return None
    items = [
        MenuItem("s", "Summary, low stock and circulation ranking", statistics_summary_action),
        MenuItem("c", "Generate statistical charts (PNG)", charts_action),
    ]
    return run_menu("System Statistics", items)


@admin_only
def statistics_summary_action():
    summary = stats_service.get_summary()
    print_header("System Summary")
    print(f"  Total books        : {summary['total_books']} (copies: {summary['total_copies']})")
    print(f"  Total users        : {summary['total_users']}")
    print(f"  Current loans      : {summary['current_loans']} (overdue: {summary['overdue_loans']})")
    print(f"  Reservations       : {summary['reservations']}")
    print(f"\n  Books with insufficient stock (fewer than {LOW_STOCK_THRESHOLD} available):")
    print_rows(stats_service.get_low_stock_books(), ["BookId", "BookName", "CurrentStock"])
    print("\n  Circulation frequency (highest first):")
    print_rows(stats_service.get_circulation_frequency(), ["BookId", "BookName", "CirculationCount"])


@admin_only
def charts_action():
    paths = chart_generator.generate_all_charts()
    if not paths:
        print("  No chart could be generated (there may be no circulation or stock data yet).")
        return
    print("  Charts saved:")
    for path in paths:
        print(f"    - {path}")


def data_menu():
    if not auth_service.is_admin():
        print("  Administrator privileges are required.")
        return None
    items = [
        MenuItem("u", "Export users (CSV)", export_users_action),
        MenuItem("b", "Export books (JSON)", export_books_action),
        MenuItem("i", "Import books (JSON or CSV)", import_books_action),
        MenuItem("m", "Import users (JSON or CSV)", import_users_action),
        MenuItem("k", "Create database backup now", backup_now_action),
        MenuItem("l", "List database backups", list_backups_action),
        MenuItem("r", "Restore database from backup", restore_backup_action),
    ]
    return run_menu("Data Import/Export and Backup", items)


@admin_only
def export_users_action():
    path = io_service.export_users_csv()
    print(f"  Users exported to: {path}" if path else "  Export failed. See the log for details.")


@admin_only
def export_books_action():
    path = io_service.export_books_json()
    print(f"  Books exported to: {path}" if path else "  Export failed. See the log for details.")


@admin_only
def import_books_action():
    path = ask("Path to a JSON or CSV file with book records: ")
    if not path:
        print("  No file given.")
        return
    _, message = io_service.import_books(path)
    print(f"  {message}")


@admin_only
def import_users_action():
    path = ask("Path to a JSON or CSV file with user records: ")
    if not path:
        print("  No file given.")
        return
    _, message = io_service.import_users(path)
    print(f"  {message}")


@admin_only
def backup_now_action():
    path = backup_manager.backup_database()
    print(f"  Backup created: {path}" if path else "  Backup failed. See the log for details.")


@admin_only
def list_backups_action():
    backups = backup_manager.list_backups()
    if not backups:
        print("  No backups found.")
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {path}")


@admin_only
def restore_backup_action():
    backups = backup_manager.list_backups()
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {path}")
    choice = ask("Enter a backup number or full file path (empty to cancel): ")
    if not choice:
        return
    path = backups[int(choice) - 1] if choice.isdigit() and 1 <= int(choice) <= len(backups) else choice
    if not confirm("Restoring replaces the current database contents."):
        print("  Restore cancelled.")
        return
    ok = backup_manager.restore_database(path)
    print("  Database restored successfully." if ok else "  Restore failed. See the log for details.")


def print_database_status_hint():
    """Kept for symmetry with the system information screen."""
    return db_manager.db_path
