"""Multi-level command-line menus for the library management system."""

import functools
import getpass

from config.settings import FILE_PATHS, MAX_BORROW_LIMIT, LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from config.database_mode import db_mode_manager
from services.auth_service import auth_service
from services.user_service import user_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.stats_service import stats_service
from services.data_service import data_service
from services.backup_service import backup_service
from utils.chart_generator import chart_generator
from utils.database import db_manager, init_database
from utils.logger import log_error
from utils.validators import validator, clean_text

CANCEL_TOKEN = "!cancel"
GLOBAL_HELP_KEYS = ("h", "?", "help")

BOOK_HEADERS = ["Book ID", "Title", "Author", "Category", "Publisher", "Published",
                "Stock", "Available", "Reserved"]


class ExitProgram(Exception):
    """Raised when the user chooses to exit the whole system."""


class OperationCancelled(Exception):
    """Raised when the user types !cancel at a prompt."""


# ---------------------------------------------------------------- input helpers
def _read(prompt=""):
    return input(prompt).strip()


def ask(prompt, validate=None, optional=False):
    """Prompt until a valid value is entered. Blank is returned only for optional prompts."""
    while True:
        value = _read(f"{prompt}: ")
        if value.lower() == CANCEL_TOKEN:
            raise OperationCancelled()
        if not value and optional:
            return ""
        if validate is None:
            if value:
                return value
            print("Input cannot be empty. Type !cancel to cancel.")
            continue
        ok, err = validate(value)
        if ok:
            return value
        print(f"Invalid input: {err} (type {CANCEL_TOKEN} to cancel)")


def optional(validate_fn):
    """Wrap a validator so that a blank value is accepted."""
    return lambda value: (True, "") if not value else validate_fn(value)


def ask_new_password():
    while True:
        first = getpass.getpass("Password: ")
        if first.strip().lower() == CANCEL_TOKEN:
            raise OperationCancelled()
        ok, err = validator.validate_password(first)
        if not ok:
            print(f"Invalid password: {err}")
            continue
        second = getpass.getpass("Confirm password: ")
        if second != first:
            print("Passwords do not match. Please try again.")
            continue
        return first


def confirm(message):
    answer = _read(f"{message} Type 'yes' to confirm, anything else cancels: ").lower()
    return answer in ("y", "yes")


def _cell(value):
    return "-" if value is None else str(value)


def print_table(headers, rows):
    if not rows:
        print("  (no records)")
        return
    str_rows = [[_cell(v) for v in row] for row in rows]
    widths = [min(max(len(h), *(len(r[i]) for r in str_rows)), 40) for i, h in enumerate(headers)]
    line = "  ".join(f"{h:<{widths[i]}}" for i, h in enumerate(headers))
    print("  " + line)
    print("  " + "-" * len(line))
    for row in str_rows:
        print("  " + "  ".join(f"{c[:widths[i]]:<{widths[i]}}" for i, c in enumerate(row)))


def book_rows(books):
    return [[b["BookId"], b["BookName"], b["Auth"], b["Category"], b["Publisher"], b["PublishTime"],
             b["NumStorage"], b["NumCanBorrow"], b["NumBookinged"]] for b in books]


def _current_student_id():
    return auth_service.current_user["StudentId"]


# ---------------------------------------------------------------- menu engine
def safe_call(handler):
    """Run a menu handler; convert unexpected errors into a friendly message."""
    try:
        return handler()
    except (ExitProgram, EOFError, KeyboardInterrupt):
        raise
    except OperationCancelled:
        print("Operation cancelled.")
        return None
    except Exception as exc:
        log_error("MENU", f"{getattr(handler, '__name__', 'handler')}: {exc}")
        print("An unexpected error occurred. The operation was cancelled; details were written to the system log.")
        return None


def run_menu(title, options, zero_label="Back"):
    """Show a menu until a handler returns True (leave) or the user chooses back/exit.
    options: list of (key, shortcut, label, handler)."""
    while True:
        print(f"\n=== {title} ===")
        for key, shortcut, label, _ in options:
            print(f"  [{key}] {label}  (shortcut: {shortcut})")
        print(f"  [0] {zero_label}    [h] Help")
        choice = _read("Select an option: ").lower()
        if not choice:
            continue
        if choice in GLOBAL_HELP_KEYS:
            show_help()
            continue
        if choice == "0":
            if zero_label == "Exit":
                raise ExitProgram()
            return
        for key, shortcut, _label, handler in options:
            if choice in (key, shortcut):
                if safe_call(handler) is True:
                    return
                break
        else:
            print("Invalid option. Please try again (or type h for help).")


def admin_only(handler):
    @functools.wraps(handler)
    def wrapper(*args, **kwargs):
        if not auth_service.is_admin():
            print("Permission denied: administrator privileges are required.")
            return None
        return handler(*args, **kwargs)
    return wrapper


# ---------------------------------------------------------------- main level
def main_menu():
    options = [
        ("1", "l", "Login", handle_login),
        ("2", "g", "Register new account", handle_register),
        ("3", "i", "System information", show_system_info),
        ("4", "h", "Help", show_help),
    ]
    run_menu("Library Management System - Main Menu", options, zero_label="Exit")


def handle_login():
    student_id = ask("Student ID", validator.validate_student_id)
    password = getpass.getpass("Password: ")
    ok, msg = auth_service.login(student_id, password)
    print(msg)
    if not ok:
        return None
    try:
        if auth_service.is_admin():
            admin_menu()
        else:
            user_menu(zero_label="Logout", include_logout=True)
    finally:
        auth_service.logout()
    print("You have been logged out.")
    return None


def handle_register():
    print("\n--- New account registration ---")
    student_id, name, password, tel = _collect_user_fields()
    ok, msg = user_service.register_user(student_id, name, password, tel)
    print(msg)
    if ok and user_service.count_admins() == 0:
        granted, _ = user_service.set_admin(student_id, True)
        if granted:
            print("No administrator exists yet, so this account has been made the initial administrator.")
    return None


def _collect_user_fields():
    student_id = ask("Student ID (letters and digits only)", validator.validate_student_id)
    name = ask("Name (1-20 characters)", validator.validate_name)
    password = ask_new_password()
    tel = ask("Contact (phone or email, optional)", validate=validator.validate_tel, optional=True)
    return student_id, name, password, tel or None


def show_system_info():
    print("\n--- System information ---")
    print(f"Database mode : {db_mode_manager.mode or 'not selected'}")
    print(f"Database file : {db_manager.db_path}")
    print(f"Connection    : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"Users         : {user_service.count_users()}")
    print(f"Books         : {book_service.count_books()}")
    print(f"Borrow limit  : {MAX_BORROW_LIMIT} books, loan period {LOAN_PERIOD_DAYS} days")
    print(f"Low-stock rule: stock below {LOW_STOCK_THRESHOLD}")
    print(f"Log file      : {FILE_PATHS['log_file']}")
    print(f"Charts folder : {FILE_PATHS['charts_dir']}")
    print(f"Backup folder : {FILE_PATHS['backup_dir']} ({len(backup_service.list_backups())} backup(s))")
    init_database()
    return None


# ---------------------------------------------------------------- help
HELP_INPUT = """
Input format instructions:
  - Student ID : 1-20 characters, letters and digits only (no spaces or symbols).
  - Name       : 1-20 characters; Chinese or English letters, digits, spaces, dots, hyphens.
  - Password   : cannot be empty (max 64 characters). Stored as an MD5 hash.
  - Contact    : optional; phone number (digits, + - ( ) spaces) or an email address, max 30.
  - Book ID    : 1-30 characters, letters, digits and hyphens (ISBN recommended).
  - Dates      : YYYY-MM-DD (e.g. 2024-09-30). Leave optional dates blank to skip.
  - Stock      : non-negative whole number.
  - Text fields may not contain < > " ' ` ; or control characters.
  - Type !cancel at any prompt to cancel the current operation.
"""

HELP_FUNCTIONS = """
Function descriptions:
  Regular user : borrow (max 5 books, 30-day loan), return, reserve a book that is out of stock
                 (queue number is shown), cancel a reservation, search books, book status,
                 and your own circulation records.
  Administrator: user management (list/add/view/edit/delete users, grant or revoke admin),
                 book management (add/update/delete/search/list books), circulation management
                 (active loans, reservation queue), statistics (overview, low-stock books,
                 circulation frequency, PNG charts), data import/export (JSON and CSV),
                 backup and recovery (backups are also made automatically every day).
  Note: the first account registered while no administrator exists becomes the administrator.
"""

HELP_SHORTCUTS = """
Shortcut keys:
  Numbers and letters shown in each menu both select the option (e.g. 1 or b for Borrow).
  0 = Back (or Exit in the main menu / Logout at the top level of a user session).
  h = Help from any menu (also '?').
  !cancel = cancel the current prompt or operation.
  Press Enter on an empty choice to redisplay the menu.
"""


def show_help():
    options = [
        ("1", "i", "Input format instructions", lambda: print(HELP_INPUT)),
        ("2", "f", "Function descriptions", lambda: print(HELP_FUNCTIONS)),
        ("3", "k", "Shortcut keys", lambda: print(HELP_SHORTCUTS)),
    ]
    run_menu("Help", options, zero_label="Back")
    return None


# ---------------------------------------------------------------- regular user menu
def user_menu(zero_label="Back", include_logout=False):
    options = [
        ("1", "b", "Borrow a book", handle_borrow),
        ("2", "r", "Return a book", handle_return),
        ("3", "v", "Reserve a book (queue)", handle_reserve),
        ("4", "c", "Cancel a reservation", handle_cancel_reservation),
        ("5", "s", "Search books", handle_search_books),
        ("6", "t", "Book status", handle_book_status),
        ("7", "m", "My circulation records", handle_my_records),
    ]
    if include_logout:
        options.append(("8", "o", "Logout", lambda: True))
    run_menu(f"User Menu ({auth_service.current_user['Name']})", options, zero_label=zero_label)
    return None


def handle_borrow():
    book_id = ask("Book ID", validator.validate_book_id)
    ok, msg = borrow_service.borrow_book(_current_student_id(), book_id)
    print(msg)
    return None


def handle_return():
    book_id = ask("Book ID", validator.validate_book_id)
    ok, msg = borrow_service.return_book(_current_student_id(), book_id)
    print(msg)
    return None


def handle_reserve():
    book_id = ask("Book ID", validator.validate_book_id)
    ok, msg = borrow_service.reserve_book(_current_student_id(), book_id)
    print(msg)
    return None


def handle_cancel_reservation():
    book_id = ask("Book ID", validator.validate_book_id)
    ok, msg = borrow_service.cancel_reservation(_current_student_id(), book_id)
    print(msg)
    return None


def handle_search_books():
    print("Search by:")
    print("  1) Title (fuzzy match)      2) Author (exact)")
    print("  3) Category (exact)         4) Book ID (exact)")
    print("  5) Publisher (exact)")
    choice = _read("Select search type: ")
    fields = {"1": ("title", "Title keyword"), "2": ("author", "Author name"),
              "3": ("category", "Category"), "4": ("book_id", "Book ID"),
              "5": ("publisher", "Publisher")}
    if choice not in fields:
        print("Invalid search type.")
        return None
    param, prompt = fields[choice]
    value = ask(prompt)
    books = book_service.search_books(**{param: value})
    print(f"\nFound {len(books)} book(s):")
    print_table(BOOK_HEADERS, book_rows(books))
    return None


def handle_book_status():
    book_id = ask("Book ID", validator.validate_book_id)
    status = borrow_service.get_book_status(book_id)
    if status is None:
        print(f"No book found with ID {book_id}.")
        return None
    book = status["book"]
    print(f"\nTitle      : {book['BookName']}")
    print(f"Book ID    : {book['BookId']}")
    print(f"Author     : {book['Auth']}")
    print(f"Category   : {_cell(book['Category'])}")
    print(f"Publisher  : {_cell(book['Publisher'])}")
    print(f"Published  : {_cell(book['PublishTime'])}")
    print(f"Stock      : {book['NumStorage']}")
    print(f"Available  : {status['available']}")
    print(f"On loan    : {status['on_loan']}")
    print(f"Reserved   : {status['reserved']}")
    if status["borrowers"]:
        print("Current borrowers:")
        print_table(["Student ID", "Name", "Borrowed", "Due date"],
                    [[b["StudentId"], b["Name"], b["BorrowTime"], b["DueDate"]] for b in status["borrowers"]])
    return None


def handle_my_records():
    data = borrow_service.get_user_circulation(_current_student_id())
    print("\n--- Currently borrowed ---")
    print_table(["Book ID", "Title", "Borrowed", "Due date", "Status"],
                [[r["BookId"], r["BookName"], r["BorrowTime"], r["DueDate"],
                  "OVERDUE" if r["Overdue"] else "On time"] for r in data["current"]])
    print("\n--- Reservations (queue) ---")
    print_table(["Book ID", "Title", "Queue #", "Requested"],
                [[r["BookId"], r["BookName"], r["BookingState"], r["BorrowTime"]]
                 for r in data["reservations"]])
    print("\n--- Past records (returned) ---")
    print_table(["Book ID", "Title", "Borrowed", "Returned"],
                [[r["BookId"], r["BookName"], r["BorrowTime"], r["ReturnTime"]] for r in data["history"]])
    return None


# ---------------------------------------------------------------- administrator menu
def admin_menu():
    if not auth_service.is_admin():
        print("Permission denied: administrator privileges are required.")
        return None
    options = [
        ("1", "u", "User management", user_management_menu),
        ("2", "k", "Book management", book_management_menu),
        ("3", "c", "Circulation management", circulation_management_menu),
        ("4", "t", "System statistics", statistics_menu),
        ("5", "d", "Data import / export", data_menu),
        ("6", "a", "Backup and recovery", backup_menu),
        ("7", "m", "Regular user functions", lambda: user_menu(zero_label="Back")),
        ("8", "o", "Logout", lambda: True),
    ]
    run_menu(f"Administrator Menu ({auth_service.current_user['Name']})", options, zero_label="Logout")
    return None


def user_management_menu():
    options = [
        ("1", "l", "List all users", handle_list_users),
        ("2", "a", "Add user", handle_add_user),
        ("3", "v", "View user details", handle_view_user),
        ("4", "e", "Edit user information", handle_edit_user),
        ("5", "x", "Delete user", handle_delete_user),
        ("6", "p", "Set user privilege level", handle_set_privilege),
    ]
    run_menu("User Management", options)
    return None


def book_management_menu():
    options = [
        ("1", "a", "Add book", handle_add_book),
        ("2", "u", "Update book", handle_update_book),
        ("3", "x", "Delete book", handle_delete_book),
        ("4", "s", "Search books", handle_search_books),
        ("5", "l", "List all books", handle_list_books),
    ]
    run_menu("Book Management", options)
    return None


def circulation_management_menu():
    options = [
        ("1", "l", "Active loans", handle_active_loans),
        ("2", "r", "Reservation queue", handle_reservation_queue),
        ("3", "s", "Book status", handle_book_status),
    ]
    run_menu("Circulation Management", options)
    return None


def statistics_menu():
    options = [
        ("1", "o", "System overview", handle_overview),
        ("2", "w", "Insufficient-stock books", handle_low_stock),
        ("3", "f", "Circulation frequency", handle_frequency),
        ("4", "c", "Generate statistical charts", handle_charts),
        ("5", "k", "Clean up old chart files", handle_chart_cleanup),
    ]
    run_menu("System Statistics", options)
    return None


def data_menu():
    options = [
        ("1", "u", "Export users to CSV", handle_export_users),
        ("2", "b", "Export books to JSON", handle_export_books),
        ("3", "i", "Import books (JSON/CSV)", handle_import_books),
        ("4", "p", "Import users (JSON/CSV)", handle_import_users),
    ]
    run_menu("Data Import / Export", options)
    return None


def backup_menu():
    options = [
        ("1", "n", "Create backup now", handle_backup_now),
        ("2", "r", "Restore from backup", handle_restore),
        ("3", "l", "List backups", handle_list_backups),
    ]
    run_menu("Backup and Recovery", options)
    return None


# ---------------------------------------------------------------- user management handlers
@admin_only
def handle_list_users():
    users = user_service.get_all_users()
    print_table(["Student ID", "Name", "Role", "Contact", "Created"],
                [[u["StudentId"], u["Name"], "Admin" if u["IsAdmin"] else "User", u["tel"],
                  u["CreateTime"]] for u in users])
    return None


@admin_only
def handle_add_user():
    print("\n--- Add user ---")
    student_id, name, password, tel = _collect_user_fields()
    ok, msg = user_service.register_user(student_id, name, password, tel)
    print(msg)
    return None


@admin_only
def handle_view_user():
    student_id = ask("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print(f"No user found with student ID {student_id}.")
        return None
    print(f"Student ID : {user['StudentId']}")
    print(f"Name       : {user['Name']}")
    print(f"Role       : {'Administrator' if user['IsAdmin'] else 'Regular user'}")
    print(f"Contact    : {_cell(user['tel'])}")
    print(f"Created    : {user['CreateTime']}")
    print(f"Updated    : {user['UpdateTime']}")
    loans = borrow_service.get_user_circulation(student_id)["current"]
    print(f"Books on loan: {len(loans)}")
    return None


@admin_only
def handle_edit_user():
    student_id = ask("Student ID to edit", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print(f"No user found with student ID {student_id}.")
        return None
    print("Leave a field blank to keep its current value.")
    name = ask(f"New name [{user['Name']}]", validate=validator.validate_name, optional=True)
    password = ask("New password (blank = keep)", validate=optional(validator.validate_password),
                   optional=True)
    tel = ask(f"New contact [{_cell(user['tel'])}]", validate=validator.validate_tel, optional=True)
    ok, msg = user_service.update_user(student_id,
                                       name=name or None,
                                       password=password or None,
                                       tel=tel or None)
    print(msg)
    return None


@admin_only
def handle_delete_user():
    student_id = ask("Student ID to delete", validator.validate_student_id)
    if student_id == _current_student_id():
        print("You cannot delete the account you are logged in with.")
        return None
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print(f"No user found with student ID {student_id}.")
        return None
    if not confirm(f"Permanently delete user {student_id} ({user['Name']}) and their history?"):
        print("Deletion cancelled.")
        return None
    ok, msg = user_service.delete_user(student_id)
    print(msg)
    return None


@admin_only
def handle_set_privilege():
    student_id = ask("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print(f"No user found with student ID {student_id}.")
        return None
    current = "Administrator" if user["IsAdmin"] else "Regular user"
    print(f"Current privilege level: {current}")
    make_admin = confirm("Grant administrator privilege?") if not user["IsAdmin"] else \
        not confirm("Remove administrator privilege? (confirm to REMOVE)")
    if student_id == _current_student_id() and not make_admin:
        print("You cannot remove your own administrator privilege while logged in.")
        return None
    ok, msg = user_service.set_admin(student_id, make_admin)
    print(msg)
    return None


# ---------------------------------------------------------------- book management handlers
@admin_only
def handle_add_book():
    print("\n--- Add book (all 7 items) ---")
    title = ask("Book title (1-30 characters)",
                lambda v: validator.validate_text(v, "Book title", 30))
    book_id = ask("Book ID (ISBN recommended)", validator.validate_book_id)
    author = ask("Author (1-20 characters)", lambda v: validator.validate_text(v, "Author", 20))
    category = ask("Category (optional, max 10)",
                   validate=optional(lambda v: validator.validate_text(v, "Category", 10)), optional=True)
    publisher = ask("Publisher (optional, max 30)",
                    validate=optional(lambda v: validator.validate_text(v, "Publisher", 30)), optional=True)
    publish_time = ask("Publication date (optional, YYYY-MM-DD)",
                       validate=optional(validator.validate_date), optional=True)
    stock = ask("Stock quantity (non-negative integer)", validator.validate_non_negative_int)
    ok, msg = book_service.add_book(title, book_id, author, category or None, publisher or None,
                                    publish_time or None, stock)
    print(msg)
    return None


@admin_only
def handle_update_book():
    book_id = ask("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print(f"No book found with ID {book_id}.")
        return None
    print_table(BOOK_HEADERS, book_rows([book]))
    print("Leave a field blank to keep its current value.")
    title = ask("New title", validate=optional(lambda v: validator.validate_text(v, "Book title", 30)),
                optional=True)
    author = ask("New author", validate=optional(lambda v: validator.validate_text(v, "Author", 20)),
                 optional=True)
    category = ask("New category", validate=optional(lambda v: validator.validate_text(v, "Category", 10)),
                   optional=True)
    publisher = ask("New publisher", validate=optional(lambda v: validator.validate_text(v, "Publisher", 30)),
                    optional=True)
    publish_time = ask("New publication date (YYYY-MM-DD)", validate=optional(validator.validate_date),
                       optional=True)
    stock = ask("New stock quantity", validate=optional(validator.validate_non_negative_int), optional=True)
    ok, msg = book_service.update_book(
        book_id,
        book_name=title or None,
        auth=author or None,
        category=category or None,
        publisher=publisher or None,
        publish_time=publish_time or None,
        num_storage=stock or None,
    )
    print(msg)
    return None


@admin_only
def handle_delete_book():
    book_id = ask("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print(f"No book found with ID {book_id}.")
        return None
    if not confirm(f"Delete book '{book['BookName']}' ({book_id}) and its reservation records?"):
        print("Deletion cancelled.")
        return None
    ok, msg = book_service.delete_book(book_id)
    print(msg)
    return None


@admin_only
def handle_list_books():
    books = book_service.get_all_books()
    print(f"\n{len(books)} book(s) in the library:")
    print_table(BOOK_HEADERS, book_rows(books))
    return None


# ---------------------------------------------------------------- circulation management handlers
@admin_only
def handle_active_loans():
    loans = borrow_service.get_active_loans()
    print(f"\n{len(loans)} active loan(s):")
    print_table(["Student ID", "Name", "Book ID", "Title", "Borrowed", "Due", "Status"],
                [[l["StudentId"], l["Name"], l["BookId"], l["BookName"], l["BorrowTime"], l["DueDate"],
                  "OVERDUE" if l["Overdue"] else "On time"] for l in loans])
    return None


@admin_only
def handle_reservation_queue():
    queue = borrow_service.get_reservation_queue()
    print(f"\n{len(queue)} reservation(s):")
    print_table(["Book ID", "Title", "Queue #", "Student ID", "Name", "Requested"],
                [[q["BookId"], q["BookName"], q["QueueNumber"], q["StudentId"], q["Name"], q["RequestDate"]]
                 for q in queue])
    return None


# ---------------------------------------------------------------- statistics handlers
@admin_only
def handle_overview():
    o = stats_service.get_overview()
    print(f"Total books          : {o['total_books']}")
    print(f"Total users          : {o['total_users']}")
    print(f"Total copies (stock) : {o['total_stock']}")
    print(f"Current loans        : {o['current_loans']}")
    print(f"Current reservations : {o['reservations']}")
    return None


@admin_only
def handle_low_stock():
    rows = stats_service.low_stock_books()
    print(f"\nBooks with stock below {LOW_STOCK_THRESHOLD}:")
    if not rows:
        print("  No books are short of stock.")
        return None
    print_table(["Book ID", "Title", "Current stock"],
                [[r["BookId"], r["BookName"], r["NumStorage"]] for r in rows])
    return None


@admin_only
def handle_frequency():
    rows = stats_service.circulation_frequency()
    print("\nCirculation frequency (most circulated first):")
    print_table(["Rank", "Book ID", "Title", "Circulations"],
                [[i, r["BookId"], r["BookName"], r["times"]] for i, r in enumerate(rows, start=1)])
    return None


@admin_only
def handle_charts():
    paths = stats_service.generate_charts()
    if not paths:
        print("No chart data available (nothing circulated or no stock yet).")
        return None
    print("Charts saved:")
    for path in paths:
        print(f"  {path}")
    return None


@admin_only
def handle_chart_cleanup():
    removed = chart_generator.clear_old_charts()
    print(f"Removed {removed} outdated chart file(s).")
    return None


# ---------------------------------------------------------------- data import/export handlers
def _ask_path(prompt):
    return _read(f"{prompt}: ")


def _nonempty_path(value):
    return (True, "") if value.strip() else (False, "Path cannot be empty.")


@admin_only
def handle_export_users():
    path = _ask_path("Output CSV path (blank = default export folder)")
    ok, msg = data_service.export_users_csv(path or None)
    print(msg)
    return None


@admin_only
def handle_export_books():
    path = _ask_path("Output JSON path (blank = default export folder)")
    ok, msg = data_service.export_books_json(path or None)
    print(msg)
    return None


@admin_only
def handle_import_books():
    path = ask("Path to a JSON or CSV file of books", validate=_nonempty_path)
    ok, msg = data_service.import_books(path)
    print(msg)
    return None


@admin_only
def handle_import_users():
    path = ask("Path to a JSON or CSV file of users (plaintext Password field)", validate=_nonempty_path)
    ok, msg = data_service.import_users(path)
    print(msg)
    return None


# ---------------------------------------------------------------- backup handlers
@admin_only
def handle_backup_now():
    path = backup_service.backup_database()
    print(f"Backup created: {path}" if path else "Backup failed. See logs/system.log.")
    return None


@admin_only
def handle_list_backups():
    backups = backup_service.list_backups()
    print(f"\n{len(backups)} backup(s) in {FILE_PATHS['backup_dir']}:")
    for path in backups:
        print(f"  {path}")
    return None


@admin_only
def handle_restore():
    handle_list_backups()
    path = ask("Path of the backup file to restore", validate=_nonempty_path)
    if not confirm("Restoring will replace the current database contents."):
        print("Restore cancelled.")
        return None
    ok, msg = backup_service.restore_database(path)
    print(msg)
    return None
