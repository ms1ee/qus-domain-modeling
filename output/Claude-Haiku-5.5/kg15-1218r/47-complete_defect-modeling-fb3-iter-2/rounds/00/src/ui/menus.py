"""Multi-level command-line menus with role-based access control and shortcut keys."""
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_service import data_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui.console import (
    CANCEL_TOKEN,
    ExitApplication,
    InputAborted,
    confirm,
    pause,
    print_header,
    print_result,
    print_table,
    prompt,
    prompt_validated,
    read_password,
)
from utils.database import db_manager
from utils.logger import log_error
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"), ("Category", "Category"),
    ("Publisher", "Publisher"), ("PublishTime", "Pub. Date"), ("NumStorage", "Stock"),
    ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved"),
]

HELP_INPUT_FORMATS = """
INPUT FORMAT INSTRUCTIONS
  Student ID : letters and digits only, 1-20 characters, no special characters.
  Name       : 1-20 characters; letters (English or Chinese), spaces, dots, hyphens.
  Password   : required, up to 64 characters. Stored as an MD5 hash.
  Contact    : optional; phone number (e.g. +1 555-0100) or e-mail address, max 30 chars.
  Book ID    : 1-30 characters; letters, digits and hyphens (ISBN recommended).
  Title      : 1-30 characters.  Author: 1-20 characters.
  Category   : optional, max 10 characters.  Publisher: optional, max 30 characters.
  Pub. date  : optional, format YYYY-MM-DD (e.g. 2024-05-31).
  Quantity   : non-negative whole number.
  Type '!cancel' at any prompt to abort the current operation.
"""

HELP_FUNCTIONS = """
FUNCTION DESCRIPTIONS
  Borrow        : borrow an available book (max 5 active loans; 30-day loan period).
  Return        : return a book you borrowed; the reservation queue is processed.
  Reserve       : join the queue for a book that is currently out of stock.
  Search books  : fuzzy title search, or exact author/category/book ID/publisher search.
  My records    : view current loans (with due dates), reservations and history.
  Book status   : view a book's details and its current circulation status.
  User mgmt     : (admin) list, add, update, delete users and change roles.
  Book mgmt     : (admin) list, add, update, delete and search books.
  Circulation   : (admin) list loans and reservations, record returns.
  Statistics    : (admin) totals, low-stock books, circulation ranking, PNG charts.
  Data          : (admin) export users (CSV) and books (JSON), import JSON/CSV, backup and restore.
"""

HELP_SHORTCUTS = """
SHORTCUT KEYS
  Every menu item can be chosen by its number or its letter shortcut (case-insensitive).
  h or ?  : show help from any menu
  0 or q  : go back to the previous menu (from the main menu: exit the system)
  Confirmations accept y / n.
"""


def show_help():
    print_header("HELP")
    print("  [1] Input format instructions")
    print("  [2] Function descriptions")
    print("  [3] Shortcut keys")
    choice = prompt("Select a help topic (Enter to return): ")
    topics = {"1": HELP_INPUT_FORMATS, "2": HELP_FUNCTIONS, "3": HELP_SHORTCUTS}
    if choice in topics:
        print(topics[choice])
        pause()


def _invoke(handler, title):
    try:
        handler()
    except (ExitApplication, InputAborted):
        raise
    except Exception as exc:  # keep the program running on unexpected errors
        log_error("MENU", f"{title}: {exc}")
        print("  An unexpected error occurred. The operation was cancelled.")
        pause()


def run_menu(title, options, is_root=False):
    """Display a menu. options: list of (number, shortcut, label, handler)."""
    while True:
        print()
        print_header(title)
        for number, shortcut, label, _ in options:
            print(f"  [{number}] {label:<40} ({shortcut})")
        print(f"  [h] Help    [0] {'Exit system' if is_root else 'Back'}")
        choice = prompt("Select an option: ").lower()
        if not choice:
            continue
        if choice in ("0", "q"):
            if is_root:
                raise ExitApplication()
            return
        if choice in ("h", "?"):
            show_help()
            continue
        selected = None
        for item in options:
            if choice in (item[0], item[1]):
                selected = item
                break
        if selected is None:
            print("  Invalid option. Please try again.")
            continue
        _invoke(selected[3], title)


def _require_admin(handler):
    def wrapper():
        if not auth_service.is_admin():
            print("  [ACCESS DENIED] Administrator privileges are required.")
            return
        handler()
    return wrapper


def _require_login(handler):
    def wrapper():
        if not auth_service.is_logged_in():
            print("  [ACCESS DENIED] Please log in first.")
            return
        handler()
    return wrapper


def _current_sid():
    return auth_service.current_user["StudentId"]


def _ask_password_confirmed():
    while True:
        pwd = read_password("New password")
        ok, msg = validator.validate_password(pwd)
        if not ok:
            print(f"  Invalid input: {msg}")
            continue
        if read_password("Confirm password") != pwd:
            print("  Passwords do not match. Please try again.")
            continue
        return pwd


def _ask_keep(label, current, validate_fn, allow_clear=False):
    """Ask for a new value. Enter keeps the current value; '-' clears it when allowed."""
    hint = "Enter keeps current" + (", '-' clears" if allow_clear else "")
    while True:
        raw = prompt(f"{label} [{current or '-'}] ({hint}): ")
        if raw == "":
            return None
        if allow_clear and raw == "-":
            return ""
        ok, msg = validate_fn(raw)
        if ok:
            return raw
        print(f"  Invalid input: {msg}")


# ---------------------------------------------------------------- main & login

def run_main_menu():
    options = [
        ("1", "l", "Login", login_flow),
        ("2", "r", "Register a new account", register_flow),
        ("3", "i", "System information", show_system_info),
        ("4", "p", "Help", show_help),
        ("5", "x", "Exit system", _exit_system),
    ]
    run_menu("MAIN MENU", options, is_root=True)


def _exit_system():
    raise ExitApplication()


def login_flow():
    print_header("LOGIN")
    sid = prompt_validated("Student ID", validator.validate_student_id)
    if sid is None:
        return
    pwd = read_password("Password")
    ok, msg = auth_service.login(sid, pwd)
    print_result(ok, msg)
    if not ok:
        pause()
        return
    try:
        if auth_service.is_admin():
            run_menu("ADMINISTRATOR MENU", admin_menu_options())
        else:
            run_menu("USER MENU", user_function_options())
    finally:
        auth_service.logout()


def register_flow():
    """Register an account. Returns the new student ID, or None."""
    print_header("USER REGISTRATION")
    print(f"  Type {CANCEL_TOKEN} at any prompt to abort.")
    sid = prompt_validated("Student ID", validator.validate_student_id)
    if sid is None:
        return None
    if user_service.get_user_by_id(sid) is not None:
        print_result(False, f"Student ID '{sid}' is already registered.")
        return None
    name = prompt_validated("Name", validator.validate_name)
    if name is None:
        return None
    pwd = _ask_password_confirmed()
    tel = prompt_validated("Contact phone/e-mail (optional)", validator.validate_tel, allow_empty=True)
    if tel is None:
        return None
    ok, msg = user_service.register_user(sid, name, pwd, tel or None)
    print_result(ok, msg)
    return sid if ok else None


def show_system_info():
    print_header("SYSTEM INFORMATION")
    print(f"  Database mode : {db_mode_manager.mode}")
    print(f"  Database file : {db_manager.db_path}")
    status = "CONNECTED" if db_manager.test_connection() else "UNAVAILABLE"
    print(f"  Connection    : {status}")
    print(f"  Log file      : {FILE_PATHS['log_file']}")
    print(f"  Charts folder : {FILE_PATHS['charts_dir']}")
    print(f"  Backup folder : {FILE_PATHS['backup_dir']} ({len(backup_service.list_backups())} backup(s))")
    print("  Table structure:")
    for table, columns in db_manager.describe_tables().items():
        print(f"    {table}:")
        for col in columns:
            pk = " (PK)" if col["pk"] else ""
            print(f"      - {col['name']} {col['type']}{pk}")
    pause()


# ---------------------------------------------------------------- regular user functions

def user_function_options():
    return [
        ("1", "b", "Borrow a book", _require_login(borrow_flow)),
        ("2", "r", "Return a book", _require_login(return_flow)),
        ("3", "v", "Reserve a book", _require_login(reserve_flow)),
        ("4", "s", "Search books", _require_login(search_books_flow)),
        ("5", "m", "My borrowing records", _require_login(my_records_flow)),
        ("6", "t", "Book status", _require_login(book_status_flow)),
    ]


def borrow_flow():
    print_header("BORROW BOOK")
    bid = prompt_validated("Book ID", validator.validate_book_id)
    if bid is None:
        return
    ok, msg = borrow_service.borrow_book(_current_sid(), bid)
    print_result(ok, msg)
    pause()


def return_flow():
    print_header("RETURN BOOK")
    bid = prompt_validated("Book ID", validator.validate_book_id)
    if bid is None:
        return
    ok, msg = borrow_service.return_book(_current_sid(), bid)
    print_result(ok, msg)
    pause()


def reserve_flow():
    print_header("RESERVE BOOK")
    bid = prompt_validated("Book ID", validator.validate_book_id)
    if bid is None:
        return
    ok, msg = borrow_service.reserve_book(_current_sid(), bid)
    print_result(ok, msg)
    pause()


def search_books_flow():
    print_header("SEARCH BOOKS")
    print("  [1] Title (fuzzy)   [2] Author (exact)   [3] Category (exact)")
    print("  [4] Book ID (exact) [5] Publisher (exact)")
    choice = prompt("Select search type: ")
    mapping = {
        "1": ("title", "Title keyword"),
        "2": ("author", "Author name"),
        "3": ("category", "Category"),
        "4": ("book_id", "Book ID"),
        "5": ("publisher", "Publisher"),
    }
    if choice not in mapping:
        print("  Invalid search type.")
        pause()
        return
    field, label = mapping[choice]
    keyword = prompt(f"{label}: ")
    if not keyword:
        print("  Search keyword cannot be empty.")
        pause()
        return
    if len(keyword) > 50 or validator.contains_control_chars(keyword):
        print("  Invalid keyword: too long or contains illegal characters.")
        pause()
        return
    print_table(book_service.search_books(field, keyword), BOOK_COLUMNS)
    pause()


def book_status_flow():
    print_header("BOOK STATUS")
    bid = prompt_validated("Book ID", validator.validate_book_id)
    if bid is None:
        return
    status = book_service.get_book_status(bid)
    if status is None:
        print_result(False, "Book not found.")
        pause()
        return
    book = status["book"]
    print(f"\n  Title        : {book['BookName']}")
    print(f"  Book ID      : {book['BookId']}")
    print(f"  Author       : {book['Auth']}")
    print(f"  Category     : {book['Category'] or '-'}")
    print(f"  Publisher    : {book['Publisher'] or '-'}")
    print(f"  Pub. date    : {book['PublishTime'] or '-'}")
    print(f"  Stock        : {book['NumStorage']}   Available: {book['NumCanBorrow']}   "
          f"Reserved: {book['NumBookinged']}")
    print(f"  Total loans  : {status['total_circulations']}")
    print("\n  Current loans:")
    print_table(status["active_loans"], [("StudentId", "Student ID"), ("UserName", "Name"),
                                         ("BorrowTime", "Borrowed on")])
    print("\n  Reservation queue:")
    print_table(status["reservations"], [("QueueNumber", "Queue No."), ("StudentId", "Student ID"),
                                         ("UserName", "Name")])
    pause()


def my_records_flow():
    print_header("MY BORROWING RECORDS")
    records = borrow_service.get_user_records(_current_sid())
    print("\n  CURRENTLY BORROWED")
    print_table(records["borrowed"], [("BookId", "Book ID"), ("BookName", "Title"),
                                      ("BorrowTime", "Borrowed"), ("DueDate", "Due"), ("Status", "Status")])
    print("\n  RESERVATIONS")
    print_table(records["reservations"], [("BookId", "Book ID"), ("BookName", "Title"),
                                          ("QueueNumber", "Queue No.")])
    print("\n  HISTORY (RETURNED)")
    print_table(records["history"], [("BookId", "Book ID"), ("BookName", "Title"),
                                     ("BorrowTime", "Borrowed"), ("ReturnTime", "Returned")])
    pause()


# ---------------------------------------------------------------- administrator

def admin_menu_options():
    return [
        ("1", "f", "Regular user functions", lambda: run_menu("USER FUNCTIONS", user_function_options())),
        ("2", "u", "User management", _require_admin(lambda: run_menu("USER MANAGEMENT", user_mgmt_options()))),
        ("3", "k", "Book management", _require_admin(lambda: run_menu("BOOK MANAGEMENT", book_mgmt_options()))),
        ("4", "c", "Circulation management",
         _require_admin(lambda: run_menu("CIRCULATION MANAGEMENT", circulation_options()))),
        ("5", "s", "System statistics", _require_admin(lambda: run_menu("SYSTEM STATISTICS", stats_options()))),
        ("6", "d", "Data management & backup", _require_admin(lambda: run_menu("DATA MANAGEMENT", data_options()))),
    ]


def user_mgmt_options():
    return [
        ("1", "l", "List all users", list_users_flow),
        ("2", "a", "Add user", add_user_flow),
        ("3", "e", "Update user information", update_user_flow),
        ("4", "d", "Delete user", delete_user_flow),
        ("5", "r", "Change user role (permission)", change_role_flow),
    ]


def list_users_flow():
    print_header("ALL USERS")
    print_table(user_service.get_all_users(), [
        ("StudentId", "Student ID"), ("Name", "Name"), ("IsAdmin", "Admin"),
        ("tel", "Contact"), ("CreateTime", "Created"),
    ])
    pause()


def add_user_flow():
    sid = register_flow()
    if sid and confirm("Grant administrator privileges to this account?"):
        ok, msg = user_service.set_role(sid, True)
        print_result(ok, msg)
    pause()


def update_user_flow():
    print_header("UPDATE USER")
    sid = prompt_validated("Student ID to update", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_result(False, "User not found.")
        pause()
        return
    name = _ask_keep("Name", user["Name"], validator.validate_name)
    tel = _ask_keep("Contact", user["tel"] or "", validator.validate_tel, allow_clear=True)
    password = _ask_password_confirmed() if confirm("Reset this user's password?") else None
    ok, msg = user_service.update_user(sid, name=name, password=password, tel=tel)
    print_result(ok, msg)
    pause()


def delete_user_flow():
    print_header("DELETE USER")
    sid = prompt_validated("Student ID to delete", validator.validate_student_id)
    if sid is None:
        return
    if sid == _current_sid():
        print_result(False, "You cannot delete the account you are logged in with.")
        pause()
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_result(False, "User not found.")
        pause()
        return
    if confirm(f"Permanently delete user '{sid}' ({user['Name']})?"):
        ok, msg = user_service.delete_user(sid)
        print_result(ok, msg)
    else:
        print("  Deletion cancelled.")
    pause()


def change_role_flow():
    print_header("CHANGE USER ROLE")
    sid = prompt_validated("Student ID", validator.validate_student_id)
    if sid is None:
        return
    if sid == _current_sid():
        print_result(False, "You cannot change your own role.")
        pause()
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_result(False, "User not found.")
        pause()
        return
    current = "administrator" if int(user["IsAdmin"] or 0) == 1 else "regular user"
    print(f"  Current role: {current}")
    value = prompt("Enter 1 for administrator or 0 for regular user: ")
    if value not in ("0", "1"):
        print_result(False, "Role must be 0 or 1.")
        pause()
        return
    ok, msg = user_service.set_role(sid, value == "1")
    print_result(ok, msg)
    pause()


def book_mgmt_options():
    return [
        ("1", "l", "List all books", list_books_flow),
        ("2", "a", "Add book", add_book_flow),
        ("3", "e", "Update book information", update_book_flow),
        ("4", "d", "Delete book", delete_book_flow),
        ("5", "s", "Search books", search_books_flow),
        ("6", "t", "Book status", book_status_flow),
    ]


def list_books_flow():
    print_header("ALL BOOKS")
    print_table(book_service.get_all_books(), BOOK_COLUMNS)
    pause()


def add_book_flow():
    print_header("ADD BOOK")
    print(f"  Type {CANCEL_TOKEN} at any prompt to abort.")
    name = prompt_validated("Title", validator.validate_book_name)
    if name is None:
        return
    bid = prompt_validated("Book ID (ISBN recommended)", validator.validate_book_id)
    if bid is None:
        return
    auth = prompt_validated("Author", validator.validate_author)
    if auth is None:
        return
    category = prompt_validated("Category (optional)", validator.validate_category, allow_empty=True)
    if category is None:
        return
    publisher = prompt_validated("Publisher (optional)", validator.validate_publisher, allow_empty=True)
    if publisher is None:
        return
    publish_time = prompt_validated("Publication date YYYY-MM-DD (optional)", validator.validate_date,
                                    allow_empty=True)
    if publish_time is None:
        return
    stock = prompt_validated("Stock quantity", validator.validate_non_negative_int, allow_empty=True)
    if stock is None:
        return
    ok, msg = book_service.add_book(
        book_name=name, book_id=bid, auth=auth, category=category or None,
        publisher=publisher or None, publish_time=publish_time or None,
        num_storage=stock or 0,
    )
    print_result(ok, msg)
    pause()


def update_book_flow():
    print_header("UPDATE BOOK")
    bid = prompt_validated("Book ID to update", validator.validate_book_id)
    if bid is None:
        return
    book = book_service.get_book_by_id(bid)
    if book is None:
        print_result(False, "Book not found.")
        pause()
        return
    name = _ask_keep("Title", book["BookName"], validator.validate_book_name)
    auth = _ask_keep("Author", book["Auth"], validator.validate_author)
    category = _ask_keep("Category", book["Category"], validator.validate_category, allow_clear=True)
    publisher = _ask_keep("Publisher", book["Publisher"], validator.validate_publisher, allow_clear=True)
    publish_time = _ask_keep("Publication date", book["PublishTime"], validator.validate_date, allow_clear=True)
    stock = _ask_keep("Stock quantity", book["NumStorage"], validator.validate_non_negative_int)
    ok, msg = book_service.update_book(
        bid, book_name=name, auth=auth, category=category, publisher=publisher,
        publish_time=publish_time, num_storage=stock,
    )
    print_result(ok, msg)
    pause()


def delete_book_flow():
    print_header("DELETE BOOK")
    bid = prompt_validated("Book ID to delete", validator.validate_book_id)
    if bid is None:
        return
    book = book_service.get_book_by_id(bid)
    if book is None:
        print_result(False, "Book not found.")
        pause()
        return
    if confirm(f"Permanently delete '{book['BookName']}' (ID: {bid})?"):
        ok, msg = book_service.delete_book(bid)
        print_result(ok, msg)
    else:
        print("  Deletion cancelled.")
    pause()


def circulation_options():
    return [
        ("1", "l", "View active loans", list_loans_flow),
        ("2", "v", "View reservation queues", list_reservations_flow),
        ("3", "r", "Record a return for a student", admin_return_flow),
    ]


def list_loans_flow():
    print_header("ACTIVE LOANS")
    print_table(borrow_service.get_active_loans(), [
        ("StudentId", "Student ID"), ("UserName", "Name"), ("BookId", "Book ID"),
        ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("DueDate", "Due"), ("Status", "Status"),
    ])
    pause()


def list_reservations_flow():
    print_header("RESERVATION QUEUES")
    print_table(borrow_service.get_active_reservations(), [
        ("BookId", "Book ID"), ("BookName", "Title"), ("QueueNumber", "Queue No."),
        ("StudentId", "Student ID"), ("UserName", "Name"), ("RequestDate", "Requested"),
    ])
    pause()


def admin_return_flow():
    print_header("RECORD RETURN")
    sid = prompt_validated("Student ID", validator.validate_student_id)
    if sid is None:
        return
    bid = prompt_validated("Book ID", validator.validate_book_id)
    if bid is None:
        return
    ok, msg = borrow_service.return_book(sid, bid)
    print_result(ok, msg)
    pause()


def stats_options():
    return [
        ("1", "o", "System overview", overview_flow),
        ("2", "w", "Low-stock books", low_stock_flow),
        ("3", "f", "Circulation frequency ranking", frequency_flow),
        ("4", "c", "Generate statistical charts (PNG)", charts_flow),
    ]


def overview_flow():
    print_header("SYSTEM OVERVIEW")
    overview = stats_service.get_overview()
    print(f"  Total books          : {overview['total_books']}")
    print(f"  Total users          : {overview['total_users']}")
    print(f"  Current loans        : {overview['active_loans']}")
    print(f"  Current reservations : {overview['active_reservations']}")
    pause()


def low_stock_flow():
    print_header(f"BOOKS WITH STOCK BELOW {LOW_STOCK_THRESHOLD}")
    print_table(stats_service.get_low_stock_books(LOW_STOCK_THRESHOLD), [
        ("BookId", "Book ID"), ("BookName", "Title"), ("NumStorage", "Current stock"),
    ])
    pause()


def frequency_flow():
    print_header("CIRCULATION FREQUENCY")
    print_table(stats_service.get_circulation_frequency(), [
        ("BookId", "Book ID"), ("BookName", "Title"), ("Frequency", "Times circulated"),
    ])
    pause()


def charts_flow():
    print_header("STATISTICAL CHARTS")
    paths = stats_service.generate_charts()
    if not paths:
        print_result(False, "No charts were generated (no data or matplotlib unavailable).")
    for path in paths:
        print(f"  Saved: {path}")
    if paths:
        print_result(True, f"{len(paths)} chart(s) saved to {FILE_PATHS['charts_dir']}")
    pause()


def data_options():
    return [
        ("1", "u", "Export users (CSV)", export_users_flow),
        ("2", "b", "Export books (JSON)", export_books_flow),
        ("3", "i", "Import data file (JSON or CSV)", import_flow),
        ("4", "k", "Back up database now", backup_now_flow),
        ("5", "l", "List backups", list_backups_flow),
        ("6", "r", "Restore database from backup", restore_flow),
        ("7", "g", "View recent system log entries", view_logs_flow),
    ]


def export_users_flow():
    path = data_service.export_users_csv()
    print_result(path is not None, f"Users exported to {path}" if path else "Export failed. See logs.")
    pause()


def export_books_flow():
    path = data_service.export_books_json()
    print_result(path is not None, f"Books exported to {path}" if path else "Export failed. See logs.")
    pause()


def import_flow():
    print_header("IMPORT DATA")
    path = prompt(f"Path to a .json or .csv file (or Enter to cancel): ")
    if not path:
        return
    ok, msg = data_service.import_file(path)
    print_result(ok, msg)
    pause()


def backup_now_flow():
    path = backup_service.backup_database("manual")
    print_result(path is not None, f"Backup created: {path}" if path else "Backup failed. See logs.")
    pause()


def list_backups_flow():
    print_header("BACKUPS")
    backups = backup_service.list_backups()
    if not backups:
        print("  No backups found.")
    for index, path in enumerate(backups, start=1):
        print(f"  [{index}] {path}")
    pause()


def restore_flow():
    print_header("RESTORE DATABASE")
    backups = backup_service.list_backups()
    if not backups:
        print_result(False, "No backups are available.")
        pause()
        return
    for index, path in enumerate(backups, start=1):
        print(f"  [{index}] {path}")
    choice = prompt("Select a backup number (Enter to cancel): ")
    if not choice:
        return
    if not choice.isdigit() or not (1 <= int(choice) <= len(backups)):
        print_result(False, "Invalid backup number.")
        pause()
        return
    if not confirm("This will replace the current database with the selected backup. Continue?"):
        print("  Restore cancelled.")
        pause()
        return
    ok = backup_service.restore_database(backups[int(choice) - 1])
    print_result(ok, "Database restored successfully." if ok else "Restore failed. See logs.")
    pause()


def view_logs_flow():
    print_header("RECENT LOG ENTRIES")
    try:
        with open(FILE_PATHS["log_file"], encoding="utf-8") as fh:
            lines = fh.readlines()[-20:]
    except FileNotFoundError:
        print_result(False, "Log file not found.")
        pause()
        return
    except PermissionError:
        print_result(False, "Permission denied when reading the log file.")
        pause()
        return
    except OSError as exc:
        print_result(False, f"Could not read the log file: {exc}")
        pause()
        return
    for line in lines:
        print("  " + line.rstrip())
    pause()


from services.user_service import user_service  # noqa: E402  (kept near use for readability)
