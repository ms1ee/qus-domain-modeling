"""Menu structure and interactive actions of the library command-line interface."""
from cli.common import (
    MenuExit,
    ask_password,
    ask_valid,
    confirm,
    print_header,
    print_table,
    prompt,
    read_password,
    run_menu,
    show_result,
)
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS, LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import db_manager
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"), ("Category", "Category"),
    ("Publisher", "Publisher"), ("PublishTime", "Published"), ("NumStorage", "Stock"),
    ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved"),
]
USER_COLUMNS = [
    ("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
    ("tel", "Contact"), ("CreateTime", "Created"),
]
LOAN_COLUMNS = [
    ("StudentId", "Student ID"), ("BookId", "Book ID"), ("BookName", "Title"),
    ("BorrowTime", "Borrowed"), ("DueDate", "Due date"), ("Overdue", "Overdue"),
]
HISTORY_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
    ("DueDate", "Due date"), ("Overdue", "Overdue"),
]
RETURNED_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
    ("ReturnTime", "Returned"),
]
RESERVATION_COLUMNS = [
    ("BookingState", "Queue #"), ("BookId", "Book ID"), ("BookName", "Title"),
]


def admin_only(func):
    """Decorator: refuse to run the wrapped menu unless an administrator is logged in."""
    def wrapper(*args, **kwargs):
        if not auth_service.is_admin():
            print("  [!] Permission denied: administrator access is required.")
            return None
        return func(*args, **kwargs)
    wrapper.__name__ = func.__name__
    return wrapper


def _role(user):
    return "Administrator" if int(user.get("IsAdmin") or 0) == 1 else "Regular user"


def _default_student_id():
    if auth_service.is_logged_in():
        return auth_service.current_user["StudentId"]
    return None


def _ask_student_id(use_session=True):
    default = _default_student_id() if use_session else None
    return ask_valid("Student ID", validator.validate_student_id, default=default)


# ---------------------------------------------------------------- account
def login_action():
    print_header("User Login")
    sid = ask_valid("Student ID", validator.validate_student_id)
    if sid is None:
        return
    password = read_password("Password: ")
    ok, msg = auth_service.login(sid, password)
    show_result(ok, msg)
    if not ok:
        return
    try:
        if auth_service.is_admin():
            run_menu("Administrator Menu", admin_menu_items(), back_label="Logout")
        else:
            run_menu("User Menu", user_menu_items(), back_label="Logout")
    finally:
        auth_service.logout()
        print("  Logged out.")


def register_action():
    print_header("User Registration")
    sid = ask_valid("Student ID (letters/digits, 1-20)", validator.validate_student_id)
    if sid is None:
        return
    name = ask_valid("Name", validator.validate_name)
    if name is None:
        return
    password = ask_password("Password")
    if password is None:
        return
    confirm_pw = read_password("Confirm password: ")
    if confirm_pw != password:
        print("  [!] Passwords do not match. Registration cancelled.")
        return
    tel = ask_valid("Contact (phone/email, optional)", validator.validate_tel)
    if tel is None:
        return
    ok, msg = user_service.register_user(sid, name, password, tel or None)
    show_result(ok, msg)


def system_info_action():
    print_header("System Information")
    connected = db_manager.test_connection()
    print(f"  Database mode : {db_mode_manager.current_mode}")
    print(f"  Database file : {db_manager.db_path}")
    print(f"  Connection    : {'OK' if connected else 'FAILED'}")
    print(f"  Log directory : {FILE_PATHS['log_dir']}")
    print(f"  Backup dir    : {FILE_PATHS['backup_dir']}")
    print(f"  Chart dir     : {FILE_PATHS['image_dir']}")
    if not connected:
        print("  [!] The database cannot be reached. Check the database file.")
        return
    try:
        for table, columns in db_manager.describe_tables().items():
            print(f"\n  Table '{table}':")
            for column in columns:
                print(f"    {column['name']:<15} {column['type']}")
    except Exception as exc:
        print(f"  [!] Could not read table structure: {exc}")


# ---------------------------------------------------------------- circulation
def borrow_action(use_session=True):
    print_header("Borrow a Book")
    sid = _ask_student_id(use_session)
    if sid is None:
        return
    bid = ask_valid("Book ID", validator.validate_book_id)
    if bid is None:
        return
    ok, msg = borrow_service.borrow_book(sid, bid)
    show_result(ok, msg)


def return_action(use_session=True):
    print_header("Return a Book")
    sid = _ask_student_id(use_session)
    if sid is None:
        return
    bid = ask_valid("Book ID", validator.validate_book_id)
    if bid is None:
        return
    ok, msg = borrow_service.return_book(sid, bid)
    show_result(ok, msg)


def reserve_action(use_session=True):
    print_header("Reserve a Book")
    sid = _ask_student_id(use_session)
    if sid is None:
        return
    bid = ask_valid("Book ID", validator.validate_book_id)
    if bid is None:
        return
    ok, msg = borrow_service.reserve_book(sid, bid)
    show_result(ok, msg)


def history_action(use_session=True):
    print_header("My Circulation History")
    sid = _ask_student_id(use_session)
    if sid is None:
        return
    history = borrow_service.get_user_history(sid)
    if history is None:
        print("  [!] History is unavailable due to a database error.")
        return
    print(f"\n  Currently borrowed ({len(history['current'])}):")
    print_table(history["current"], HISTORY_COLUMNS)
    print(f"\n  Reservations ({len(history['reservations'])}):")
    print_table(history["reservations"], RESERVATION_COLUMNS)
    print(f"\n  Returned (past records) ({len(history['returned'])}):")
    print_table(history["returned"], RETURNED_COLUMNS)


def circulation_overdue_action():
    print_header(f"Overdue Loans (loan period {LOAN_PERIOD_DAYS} days)")
    print_table(borrow_service.list_active_loans(overdue_only=True), LOAN_COLUMNS)


def list_loans_action():
    print_header("Active Loans")
    print_table(borrow_service.list_active_loans(), LOAN_COLUMNS)


# ---------------------------------------------------------------- books
def search_books_action():
    print_header("Book Search")
    print("  Leave a field empty to skip it. Title is a fuzzy match; others are exact.")
    title = prompt("Title keyword: ")
    author = prompt("Author: ")
    category = prompt("Category: ")
    book_id = prompt("Book ID: ")
    publisher = prompt("Publisher: ")
    rows = book_service.search_books(title or None, author or None, category or None,
                                     book_id or None, publisher or None)
    print_table(rows, BOOK_COLUMNS)


def list_books_action():
    print_header("All Books")
    print_table(book_service.get_all_books(), BOOK_COLUMNS)


def book_status_action():
    print_header("Book Status")
    bid = ask_valid("Book ID", validator.validate_book_id)
    if bid is None:
        return
    status = book_service.get_book_status(bid)
    if status is None:
        print("  [!] Book not found, or the database is unavailable.")
        return
    book = status["book"]
    fields = [("Title", "BookName"), ("Book ID", "BookId"), ("Author", "Auth"),
              ("Category", "Category"), ("Publisher", "Publisher"),
              ("Publish date", "PublishTime"), ("Total stock", "NumStorage"),
              ("Available", "NumCanBorrow"), ("Reservations", "NumBookinged")]
    for label, key in fields:
        value = book.get(key)
        print(f"  {label:<14}: {'-' if value in (None, '') else value}")
    print("\n  Current loans:")
    print_table(status["loans"], [("StudentId", "Student ID"), ("BorrowTime", "Borrowed"),
                                  ("DueDate", "Due date"), ("Overdue", "Overdue")])
    print("\n  Reservation queue:")
    print_table(status["reservations"], [("BookingState", "Queue #"), ("StudentId", "Student ID")])


@admin_only
def add_book_action():
    print_header("Add a Book")
    title = ask_valid("Book title (1-30 chars)", validator.validate_book_name)
    if title is None:
        return
    bid = ask_valid("Book ID (letters/digits/hyphen)", validator.validate_book_id)
    if bid is None:
        return
    author = ask_valid("Author (1-20 chars)", validator.validate_author)
    if author is None:
        return
    category = ask_valid("Category (optional, max 10)",
                         lambda v: validator.validate_optional_text(v, "Category", 10))
    if category is None:
        return
    publisher = ask_valid("Publisher (optional, max 30)",
                          lambda v: validator.validate_optional_text(v, "Publisher", 30))
    if publisher is None:
        return
    publish_time = ask_valid("Publication date (YYYY-MM-DD, optional)",
                             validator.validate_optional_date)
    if publish_time is None:
        return
    stock = ask_valid("Stock quantity",
                      lambda v: validator.validate_non_negative_int(v, "Stock quantity"))
    if stock is None:
        return
    ok, msg = book_service.add_book(title, bid, author, category or None, publisher or None,
                                    publish_time or None, int(stock))
    show_result(ok, msg)


@admin_only
def update_book_action():
    print_header("Update a Book")
    bid = ask_valid("Book ID", validator.validate_book_id)
    if bid is None:
        return
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  [!] Book not found.")
        return
    print(f"  Current: '{book['BookName']}' by {book['Auth']}, stock {book['NumStorage']}, "
          f"available {book['NumCanBorrow']}")
    fields = {
        "1": ("BookName", "Title", validator.validate_book_name),
        "2": ("Auth", "Author", validator.validate_author),
        "3": ("Category", "Category", lambda v: validator.validate_optional_text(v, "Category", 10)),
        "4": ("Publisher", "Publisher", lambda v: validator.validate_optional_text(v, "Publisher", 30)),
        "5": ("PublishTime", "Publication date", validator.validate_optional_date),
        "6": ("NumStorage", "Stock quantity",
              lambda v: validator.validate_non_negative_int(v, "Stock quantity")),
    }
    print("  [1] Title  [2] Author  [3] Category  [4] Publisher  [5] Publication date  "
          "[6] Stock quantity  [0] Cancel")
    choice = prompt("Select field: ")
    if choice not in fields:
        return
    column, label, check = fields[choice]
    value = ask_valid(f"New {label}", check)
    if value is None:
        return
    ok, msg = book_service.update_book(bid, {column: value})
    show_result(ok, msg)


@admin_only
def delete_book_action():
    print_header("Delete a Book")
    bid = ask_valid("Book ID", validator.validate_book_id)
    if bid is None:
        return
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  [!] Book not found.")
        return
    print(f"  Book: '{book['BookName']}' by {book['Auth']} (stock {book['NumStorage']})")
    if not confirm("Are you sure you want to delete this book? Only books without circulation records can be deleted"):
        print("  Deletion cancelled.")
        return
    ok, msg = book_service.delete_book(bid)
    show_result(ok, msg)


def book_menu_items():
    return [
        ("a", "Add book", add_book_action),
        ("u", "Update book", update_book_action),
        ("d", "Delete book", delete_book_action),
        ("s", "Search books", search_books_action),
        ("v", "View book status", book_status_action),
        ("l", "List all books", list_books_action),
    ]


# ---------------------------------------------------------------- users
@admin_only
def list_users_action():
    print_header("All Users")
    rows = user_service.get_all_users()
    for row in rows:
        row["Role"] = _role(row)
    print_table(rows, USER_COLUMNS)


@admin_only
def update_user_action():
    print_header("Update User")
    sid = ask_valid("Student ID", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  [!] User not found.")
        return
    print(f"  Current: {user['Name']} | contact: {user['tel'] or '-'} | role: {_role(user)}")
    print("  [1] Name  [2] Password  [3] Contact  [0] Cancel")
    choice = prompt("Select field: ")
    if choice == "1":
        value = ask_valid("New name", validator.validate_name)
        if value is None:
            return
        ok, msg = user_service.update_user(sid, name=value)
    elif choice == "2":
        value = ask_password("New password")
        if value is None:
            return
        ok, msg = user_service.update_user(sid, password=value)
    elif choice == "3":
        value = ask_valid("New contact (optional)", validator.validate_tel)
        if value is None:
            return
        ok, msg = user_service.update_user(sid, tel=value)
    else:
        return
    show_result(ok, msg)


@admin_only
def delete_user_action():
    print_header("Delete User")
    sid = ask_valid("Student ID", validator.validate_student_id)
    if sid is None:
        return
    if auth_service.is_logged_in() and sid == auth_service.current_user["StudentId"]:
        print("  [!] You cannot delete the account you are logged in with.")
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  [!] User not found.")
        return
    if not confirm(f"Delete user {sid} ({user['Name']})? Past circulation records will be removed"):
        print("  Deletion cancelled.")
        return
    ok, msg = user_service.delete_user(sid)
    show_result(ok, msg)


@admin_only
def change_role_action():
    print_header("Change User Permission Level")
    sid = ask_valid("Student ID", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  [!] User not found.")
        return
    print(f"  Current role of {sid}: {_role(user)}")
    print("  [1] Administrator  [2] Regular user  [0] Cancel")
    choice = prompt("Select new role: ")
    if choice not in ("1", "2"):
        return
    ok, msg = user_service.set_admin_role(sid, choice == "1")
    show_result(ok, msg)
    if ok and auth_service.is_logged_in() and sid == auth_service.current_user["StudentId"]:
        auth_service.refresh_current_user()


def user_management_items():
    return [
        ("l", "List users", list_users_action),
        ("a", "Register new user", register_action),
        ("u", "Update user information", update_user_action),
        ("d", "Delete user", delete_user_action),
        ("p", "Change permission level", change_role_action),
    ]


# ---------------------------------------------------------------- statistics
@admin_only
def overview_action():
    print_header("System Overview")
    overview = stats_service.get_overview()
    print(f"  Total books        : {overview['total_books']}")
    print(f"  Total users        : {overview['total_users']}")
    print(f"  Current loans      : {overview['current_loans']}")
    print(f"  Current reservations: {overview['current_reservations']}")


@admin_only
def low_stock_action():
    print_header(f"Books With Stock Below {LOW_STOCK_THRESHOLD}")
    print_table(stats_service.get_low_stock_books(),
                [("BookId", "Book ID"), ("BookName", "Title"), ("NumStorage", "Stock")])


@admin_only
def frequency_action():
    print_header("Circulation Frequency")
    print_table(stats_service.get_circulation_frequency(),
                [("BookId", "Book ID"), ("BookName", "Title"), ("Times", "Circulations")])


@admin_only
def charts_action():
    print_header("Generate Statistical Charts")
    paths = stats_service.generate_charts()
    if not paths:
        print("  [!] No charts were generated (no data or matplotlib unavailable).")
        return
    for path in paths:
        print(f"  [OK] Chart saved: {path}")


def statistics_items():
    return [
        ("o", "Overview", overview_action),
        ("s", "Low-stock books", low_stock_action),
        ("f", "Circulation frequency", frequency_action),
        ("c", "Generate charts (PNG)", charts_action),
    ]


# ---------------------------------------------------------------- data
@admin_only
def export_users_action():
    print_header("Export Users")
    fmt = prompt("Format [csv/json] (default csv): ").lower() or "csv"
    if fmt not in ("csv", "json"):
        print("  [!] Unsupported format.")
        return
    path = prompt("Output file (Enter for default): ") or data_io_service.default_export_path("users", fmt)
    ok, msg = data_io_service.export_users(path, fmt)
    show_result(ok, msg)


@admin_only
def export_books_action():
    print_header("Export Books")
    fmt = prompt("Format [json/csv] (default json): ").lower() or "json"
    if fmt not in ("csv", "json"):
        print("  [!] Unsupported format.")
        return
    path = prompt("Output file (Enter for default): ") or data_io_service.default_export_path("books", fmt)
    ok, msg = data_io_service.export_books(path, fmt)
    show_result(ok, msg)


@admin_only
def import_users_action():
    print_header("Import Users")
    path = prompt("Path to .json or .csv file (0 to cancel): ")
    if not path or path == "0":
        return
    ok, msg = data_io_service.import_users(path)
    show_result(ok, msg)


@admin_only
def import_books_action():
    print_header("Import Books")
    path = prompt("Path to .json or .csv file (0 to cancel): ")
    if not path or path == "0":
        return
    ok, msg = data_io_service.import_books(path)
    show_result(ok, msg)


def data_items():
    return [
        ("e", "Export users (CSV/JSON)", export_users_action),
        ("b", "Export books (JSON/CSV)", export_books_action),
        ("i", "Import users (JSON/CSV)", import_users_action),
        ("m", "Import books (JSON/CSV)", import_books_action),
    ]


# ---------------------------------------------------------------- backup
@admin_only
def backup_now_action():
    print_header("Back Up Database")
    path = backup_service.backup_database()
    if path:
        show_result(True, f"Backup saved to {path}")
    else:
        show_result(False, "Backup failed. See logs/system.log for details.")


@admin_only
def list_backups_action():
    print_header("Available Backups")
    backups = backup_service.list_backups()
    if not backups:
        print("  (no backups found)")
    for index, path in enumerate(backups, start=1):
        print(f"  [{index}] {path}")


@admin_only
def restore_action():
    print_header("Restore From Backup")
    backups = backup_service.list_backups()
    for index, path in enumerate(backups, start=1):
        print(f"  [{index}] {path}")
    choice = prompt("Enter backup number or file path (0 to cancel): ")
    if not choice or choice == "0":
        return
    path = backups[int(choice) - 1] if choice.isdigit() and 0 < int(choice) <= len(backups) else choice
    if not confirm("Restoring replaces the current database (a safety backup is created first). Continue?"):
        print("  Restore cancelled.")
        return
    ok = backup_service.restore_database(path)
    show_result(ok, "Database restored successfully." if ok else "Restore failed. Check the backup file.")


@admin_only
def periodic_backup_action():
    print_header("Periodic Backup")
    started = backup_service.start_periodic_backup()
    show_result(started, "Automatic backup started (every 24 hours)." if started
                else "Automatic backup is already running.")


def backup_items():
    return [
        ("b", "Back up database now", backup_now_action),
        ("l", "List backups", list_backups_action),
        ("r", "Restore from backup", restore_action),
        ("p", "Start periodic automatic backup", periodic_backup_action),
    ]


# ---------------------------------------------------------------- regular functions
def user_menu_items():
    return [
        ("b", "Borrow a book", lambda: borrow_action(True)),
        ("r", "Return a book", lambda: return_action(True)),
        ("v", "Reserve a book", lambda: reserve_action(True)),
        ("s", "Search books", search_books_action),
        ("d", "Book status", book_status_action),
        ("m", "My circulation history", lambda: history_action(True)),
    ]


# ---------------------------------------------------------------- admin submenus
@admin_only
def user_management_menu():
    run_menu("User Management", user_management_items())


@admin_only
def book_menu():
    run_menu("Book Management", book_menu_items())


@admin_only
def circulation_menu():
    run_menu("Circulation Management", [
        ("l", "List active loans", list_loans_action),
        ("o", "List overdue loans", circulation_overdue_action),
        ("b", "Borrow for a reader", lambda: borrow_action(False)),
        ("r", "Return for a reader", lambda: return_action(False)),
        ("v", "Reserve for a reader", lambda: reserve_action(False)),
        ("h", "History of a reader", lambda: history_action(False)),
    ])


@admin_only
def stats_menu():
    run_menu("System Statistics", statistics_items())


@admin_only
def data_menu():
    run_menu("Data Import / Export", data_items())


@admin_only
def backup_menu():
    run_menu("Backup and Recovery", backup_items())


def user_functions_menu():
    run_menu("Regular User Functions", user_menu_items())


def admin_menu_items():
    return [
        ("u", "User management", user_management_menu),
        ("k", "Book management", book_menu),
        ("c", "Circulation management", circulation_menu),
        ("t", "System statistics and charts", stats_menu),
        ("e", "Data import / export", data_menu),
        ("p", "Backup and recovery", backup_menu),
        ("f", "Regular user functions", user_functions_menu),
    ]


def circulation_public_items():
    return [
        ("b", "Borrow a book (no login needed)", lambda: borrow_action(False)),
        ("r", "Return a book (no login needed)", lambda: return_action(False)),
        ("v", "Reserve a book (no login needed)", lambda: reserve_action(False)),
    ]


def run_main_menu():
    run_menu("Library Management System - Main Menu", [
        ("l", "User login", login_action),
        ("r", "User registration", register_action),
        ("s", "Search books", search_books_action),
        ("c", "Borrow / return / reserve (no login)",
         lambda: run_menu("Circulation (no login required)", circulation_public_items())),
        ("i", "System information", system_info_action),
        ("p", "Help information", lambda: run_menu("Help", [
            ("f", "Input format instructions", lambda: print(HELP_FORMATS_REF())),
            ("d", "Function descriptions", lambda: print(HELP_FUNCTIONS_REF())),
            ("k", "Shortcut keys", lambda: print(HELP_SHORTCUTS_REF())),
        ])),
        ("x", "Exit system", _exit_program),
    ], back_label="Exit")


def _exit_program():
    raise MenuExit()


def HELP_FORMATS_REF():
    from cli.common import HELP_FORMATS
    return HELP_FORMATS


def HELP_FUNCTIONS_REF():
    from cli.common import HELP_FUNCTIONS
    return HELP_FUNCTIONS


def HELP_SHORTCUTS_REF():
    from cli.common import HELP_SHORTCUTS
    return HELP_SHORTCUTS
