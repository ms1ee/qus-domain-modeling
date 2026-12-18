"""Command-line screens: builds the menu tree and connects it to the service layer."""
import functools
import os

from config.settings import BORROW_LIMITS, FILE_PATHS, LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_service import data_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui.menu import ExitProgram, Menu, confirm, print_header, prompt
from utils.backup import backup_manager
from utils.database import db_manager
from utils.validators import validator

APP_VERSION = "1.0.0"

BOOK_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"), ("Category", "Category"),
    ("Publisher", "Publisher"), ("PublishTime", "Pub. date"), ("NumStorage", "Stock"),
    ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved"),
]
USER_COLUMNS = [
    ("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
    ("tel", "Contact"), ("CreateTime", "Registered"),
]
LOAN_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
                ("DueDate", "Due date"), ("Overdue", "Overdue")]
RESERVATION_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("BookingState", "Queue no.")]
HISTORY_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
                   ("ReturnTime", "Returned")]
ACTIVE_LOAN_COLUMNS = [("StudentId", "Student ID"), ("Name", "Name"), ("BookId", "Book ID"),
                       ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("DueDate", "Due date"),
                       ("Overdue", "Overdue")]
BORROWER_COLUMNS = [("StudentId", "Student ID"), ("Name", "Name"), ("BorrowTime", "Borrowed")]
QUEUE_COLUMNS = [("QueueNumber", "Queue no."), ("StudentId", "Student ID"), ("Name", "Name")]
LOW_STOCK_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("NumStorage", "Stock"),
                     ("NumCanBorrow", "Available")]
FREQUENCY_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("Times", "Times circulated")]


# ---------------------------------------------------------------- helpers and decorators

def login_required(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_logged_in():
            print("Authentication required: please log in first.")
            return None
        return func(*args, **kwargs)
    return wrapper


def admin_required(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_logged_in():
            print("Authentication required: please log in first.")
            return None
        if not auth_service.is_admin():
            print("Permission denied: administrator privileges are required.")
            return None
        return func(*args, **kwargs)
    return wrapper


def _cell(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return "Yes" if value else "No"
    text = str(value)
    return text if len(text) <= 30 else text[:27] + "..."


def _print_table(rows, columns):
    if not rows:
        print("  (no records)")
        return
    headers = [label for _key, label in columns]
    body = [[_cell(row.get(key)) for key, _label in columns] for row in rows]
    widths = [max(len(headers[i]), *(len(line[i]) for line in body)) for i in range(len(columns))]
    print("  " + "  ".join(h.ljust(w) for h, w in zip(headers, widths)))
    print("  " + "  ".join("-" * w for w in widths))
    for line in body:
        print("  " + "  ".join(c.ljust(w) for c, w in zip(line, widths)))
    print(f"  Total: {len(rows)}")


def _show(result):
    ok, message = result
    print(("[OK] " if ok else "[ERROR] ") + message)


def _require_text(label):
    def check(value):
        return (bool(value and value.strip()), f"{label} cannot be empty.")
    return check


def _format_check(value):
    return (value.lower() in ("csv", "json"), "Format must be csv or json.")


def _report_file(path, label):
    if path:
        print(f"{label}: {path}")
    else:
        print("Export failed. Check the log and the directory permissions.")


def _target_student():
    """Regular users act on their own account; administrators are asked for the reader's ID."""
    if auth_service.is_admin():
        return prompt("Student ID of the reader", validator.validate_student_id)
    return auth_service.current_student_id()


def _keep_or_clear(value):
    """Map prompt input for optional fields: '' keeps, '-' clears, otherwise sets."""
    if value == "":
        return None
    if value == "-":
        return ""
    return value


# ---------------------------------------------------------------- circulation screens

@login_required
def borrow_screen():
    print_header("Borrow a Book")
    sid = _target_student()
    bid = prompt("Book ID", validator.validate_book_id)
    _show(borrow_service.borrow_book(sid, bid))


@login_required
def return_screen():
    print_header("Return a Book")
    sid = _target_student()
    bid = prompt("Book ID", validator.validate_book_id)
    _show(borrow_service.return_book(sid, bid))


@login_required
def reserve_screen():
    print_header("Reserve a Book")
    sid = _target_student()
    bid = prompt("Book ID", validator.validate_book_id)
    _show(borrow_service.reserve_book(sid, bid))


@login_required
def my_history_screen():
    print_header("Circulation History")
    sid = _target_student()
    history = borrow_service.get_user_history(sid)
    if history is None:
        print("Unable to load the circulation history.")
        return
    print("\n-- Currently borrowed --")
    _print_table(history["current"], LOAN_COLUMNS)
    print("\n-- Reservations --")
    _print_table(history["reservations"], RESERVATION_COLUMNS)
    print("\n-- Past records (returned) --")
    _print_table(history["history"], HISTORY_COLUMNS)


@admin_required
def active_loans_screen():
    print_header("All Active Loans")
    _print_table(borrow_service.get_active_loans(), ACTIVE_LOAN_COLUMNS)


# ---------------------------------------------------------------- query screens

@login_required
def advanced_search_screen():
    print_header("Book Search (fill any conditions; press Enter to skip one)")
    title = prompt("Title keyword (fuzzy match)", validator.validate_book_name, allow_empty=True)
    author = prompt("Author (exact match)", validator.validate_author, allow_empty=True)
    category = prompt("Category (exact match)", validator.validate_category, allow_empty=True)
    book_id = prompt("Book ID (exact match)", validator.validate_book_id, allow_empty=True)
    publisher = prompt("Publisher (exact match)", validator.validate_publisher, allow_empty=True)
    rows = book_service.search_books(title=title or None, author=author or None, category=category or None,
                                     book_id=book_id or None, publisher=publisher or None)
    print(f"Found {len(rows)} book(s).")
    _print_table(rows, BOOK_COLUMNS)


@login_required
def list_all_books_screen():
    print_header("All Books")
    _print_table(book_service.get_all_books(), BOOK_COLUMNS)


@login_required
def book_status_screen():
    print_header("Book Status")
    bid = prompt("Book ID", validator.validate_book_id)
    status = book_service.get_book_status(bid)
    if status is None:
        print("Book not found.")
        return
    book = status["book"]
    print(f"  Title          : {book['BookName']}")
    print(f"  Book ID        : {book['BookId']}")
    print(f"  Author         : {book['Auth']}")
    print(f"  Category       : {book['Category'] or '-'}")
    print(f"  Publisher      : {book['Publisher'] or '-'}")
    print(f"  Publish date   : {book['PublishTime'] or '-'}")
    print(f"  Stock          : {book['NumStorage']}")
    print(f"  Available      : {book['NumCanBorrow']}")
    print(f"  Reserved       : {book['NumBookinged']}")
    print(f"  Times circulated: {status['times_circulated']}")
    print("\n-- Current loans --")
    _print_table(status["loans"], BORROWER_COLUMNS)
    print("\n-- Reservation queue --")
    _print_table(status["reservations"], QUEUE_COLUMNS)


def query_menu():
    Menu("Book Query", [
        ("s", "Search books (multi-condition)", advanced_search_screen),
        ("l", "List all books", list_all_books_screen),
        ("d", "Book status and circulation", book_status_screen),
    ], back_label="Back").run()


def build_user_menu(back_label="Logout"):
    return Menu("Regular User Menu", [
        ("b", "Borrow a book", borrow_screen),
        ("t", "Return a book", return_screen),
        ("v", "Reserve a book", reserve_screen),
        ("s", "Query books", query_menu),
        ("m", "My circulation history", my_history_screen),
    ], back_label=back_label)


def regular_functions_menu():
    build_user_menu(back_label="Back").run()


# ---------------------------------------------------------------- authentication screens

def login_screen():
    print_header("User Login")
    sid = prompt("Student ID", validator.validate_student_id)
    pwd = prompt("Password", validator.validate_password, secret=True)
    ok, message = auth_service.login(sid, pwd)
    print(message)
    if not ok:
        return
    try:
        if auth_service.is_admin():
            build_admin_menu().run()
        else:
            build_user_menu().run()
    finally:
        auth_service.logout()
        print("You have logged out.")


def register_screen():
    print_header("User Registration")
    print("Fill in the required details. Type '!' at any prompt to cancel.")
    sid = prompt("Student ID (1-20 letters/digits)", validator.validate_student_id)
    if user_service.get_user_by_id(sid):
        print("Student ID already registered. Please log in instead.")
        return
    name = prompt("Name", validator.validate_name)
    pwd = prompt("Password (6-32 characters)", validator.validate_password, secret=True)
    pwd_again = prompt("Confirm password", validator.validate_password, secret=True)
    if pwd != pwd_again:
        print("The passwords do not match. Registration cancelled.")
        return
    tel = prompt("Contact phone or e-mail", validator.validate_tel, allow_empty=True)
    ok, message = user_service.register_user(sid, name, pwd, tel or None)
    print(message)


def system_info_screen():
    print_header("System Information")
    print(f"  Application version : {APP_VERSION}")
    print("  Database mode       : SQLite")
    print(f"  Database file       : {db_manager.db_path}")
    print(f"  Connection status   : {'Connected' if db_manager.test_connection() else 'NOT CONNECTED'}")
    for table in ("user", "book", "user_book"):
        rows = db_manager.execute_query(f"SELECT COUNT(*) AS c FROM {table}")
        print(f"  Records in {table:<9}: {rows[0]['c'] if rows else 'unavailable'}")
    print(f"  Loan period         : {LOAN_PERIOD_DAYS} days")
    print(f"  Borrow limits       : users {BORROW_LIMITS['user']}, administrators {BORROW_LIMITS['admin']}")
    print(f"  Backup directory    : {FILE_PATHS['backup_dir']}")
    print(f"  Charts directory    : {FILE_PATHS['charts_dir']}")
    print(f"  Log file            : {FILE_PATHS['log_file']}")


def help_input_format():
    print_header("Input Format Instructions")
    print("  Student ID : 1-20 characters, letters and digits only.")
    print("  Name       : 1-20 characters, Chinese characters or English letters.")
    print("  Password   : 6-32 characters.")
    print("  Contact    : optional, 1-30 characters, phone number or e-mail address.")
    print("  Book ID    : 1-30 characters, letters, digits and hyphens (ISBN recommended).")
    print("  Book title : 1-30 characters.   Author: 1-20 characters.")
    print("  Category   : 1-10 characters.   Publisher: 1-30 characters.")
    print("  Dates      : YYYY-MM-DD, e.g. 2024-03-15 (must be a real calendar date).")
    print("  Stock      : non-negative whole number.")


def help_functions():
    print_header("Function Descriptions")
    print("  Regular users : borrow, return, reserve and query books; view own circulation history.")
    print(f"                  Borrowing limit: {BORROW_LIMITS['user']} books; loan period {LOAN_PERIOD_DAYS} days.")
    print("  Reservations  : when no copy is available, join the queue (first come, first served).")
    print("                  A returned copy is held for the first user in the queue.")
    print("  Administrators: user management, book management, circulation management,")
    print(f"                  system statistics and charts, data import/export, backup and restore.")
    print(f"                  Borrowing limit: {BORROW_LIMITS['admin']} books.")
    print(f"  Low stock     : books with fewer than {LOW_STOCK_THRESHOLD} copies are listed in statistics.")


def help_shortcuts():
    print_header("Shortcut Keys and Navigation")
    print("  Enter the menu number or the shortcut letter shown in [brackets].")
    print("  0 or q : return to the previous menu (or log out / exit from the top level).")
    print("  !      : cancel the current input or operation at any prompt.")
    print("  Passwords are hidden while typing.")
    print("  Critical actions (deleting books or users, restoring backups) ask for y/n confirmation.")


def help_screen():
    Menu("Help", [
        ("f", "Input format instructions", help_input_format),
        ("d", "Function descriptions", help_functions),
        ("k", "Shortcut keys", help_shortcuts),
    ], back_label="Back").run()


def _exit_program():
    raise ExitProgram()


def build_main_menu():
    return Menu("LIBRARY MANAGEMENT SYSTEM - Main Menu", [
        ("l", "User login", login_screen),
        ("r", "User registration", register_screen),
        ("i", "System information", system_info_screen),
        ("h", "Help", help_screen),
        ("x", "Exit system", _exit_program),
    ], back_label="Exit system")


# ---------------------------------------------------------------- administrator: users

@admin_required
def list_users_screen():
    print_header("All Users")
    rows = []
    for user in user_service.get_all_users():
        item = dict(user)
        item["Role"] = "Administrator" if int(user.get("IsAdmin") or 0) == 1 else "Regular user"
        rows.append(item)
    _print_table(rows, USER_COLUMNS)


@admin_required
def view_user_screen():
    print_header("User Details")
    sid = prompt("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        return
    print(f"  Student ID : {user['StudentId']}")
    print(f"  Name       : {user['Name']}")
    print(f"  Role       : {'Administrator' if int(user['IsAdmin'] or 0) == 1 else 'Regular user'}")
    print(f"  Contact    : {user['tel'] or '-'}")
    print(f"  Registered : {user['CreateTime']}")
    print(f"  Updated    : {user['UpdateTime']}")


@admin_required
def edit_user_screen():
    print_header("Edit User")
    sid = prompt("Student ID to edit", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        return
    print(f"  Current name: {user['Name']}   Current contact: {user['tel'] or '-'}")
    name = prompt("New name", validator.validate_name, allow_empty=True)
    tel = prompt("New contact", validator.validate_tel, allow_empty=True)
    pwd = prompt("New password", validator.validate_password, allow_empty=True, secret=True)
    _show(user_service.update_user(sid, name or None, tel or None, pwd or None))


@admin_required
def change_role_screen():
    print_header("Change User Role")
    sid = prompt("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        return
    if sid == auth_service.current_student_id():
        print("You cannot change your own role.")
        return
    make_admin = int(user["IsAdmin"] or 0) != 1
    target = "Administrator" if make_admin else "Regular user"
    if not confirm(f"Change the role of {sid} to {target}?"):
        print("Operation cancelled.")
        return
    _show(user_service.set_user_role(sid, make_admin))


@admin_required
def delete_user_screen():
    print_header("Delete User")
    sid = prompt("Student ID to delete", validator.validate_student_id)
    if sid == auth_service.current_student_id():
        print("You cannot delete the account you are logged in with.")
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        return
    if not confirm(f"Delete user {sid} ({user['Name']}) and all their records? This cannot be undone."):
        print("Deletion cancelled.")
        return
    _show(user_service.delete_user(sid))


def user_management_menu():
    @admin_required
    def _guard():
        Menu("User Management", [
            ("l", "List all users", list_users_screen),
            ("v", "View user details", view_user_screen),
            ("r", "Register a new user", register_screen),
            ("e", "Edit user information", edit_user_screen),
            ("p", "Change user role (permissions)", change_role_screen),
            ("d", "Delete user", delete_user_screen),
        ], back_label="Back").run()
    _guard()


# ---------------------------------------------------------------- administrator: books

def _unique_book_id(value):
    ok, message = validator.validate_book_id(value)
    if not ok:
        return ok, message
    if book_service.get_book_by_id(value) is not None:
        return False, "This Book ID already exists. Please use a unique ID."
    return True, ""


@admin_required
def add_book_screen():
    print_header("Add New Book")
    name = prompt("Book title", validator.validate_book_name)
    bid = prompt("Book ID (unique)", _unique_book_id)
    author = prompt("Author", validator.validate_author)
    category = prompt("Category", validator.validate_category, allow_empty=True)
    publisher = prompt("Publisher", validator.validate_publisher, allow_empty=True)
    pub_date = prompt("Publication date (YYYY-MM-DD)", validator.validate_date, allow_empty=True)
    stock = prompt("Stock quantity", validator.validate_stock)
    _show(book_service.add_book(name, bid, author, category or None, publisher or None,
                                pub_date or None, int(stock)))


@admin_required
def edit_book_screen():
    print_header("Edit Book")
    print("Press Enter to keep a value. For optional fields, type '-' to clear it.")
    bid = prompt("Book ID to edit", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("Book not found.")
        return
    print(f"  Current: {book['BookName']} / {book['Auth']} / stock {book['NumStorage']}")
    name = prompt("New title", validator.validate_book_name, allow_empty=True)
    author = prompt("New author", validator.validate_author, allow_empty=True)
    category = prompt("New category", lambda v: (True, "") if v == "-" else validator.validate_category(v),
                      allow_empty=True)
    publisher = prompt("New publisher", lambda v: (True, "") if v == "-" else validator.validate_publisher(v),
                       allow_empty=True)
    pub_date = prompt("New publication date", lambda v: (True, "") if v == "-" else validator.validate_date(v),
                      allow_empty=True)
    stock = prompt("New stock quantity", validator.validate_stock, allow_empty=True)
    _show(book_service.update_book(
        bid,
        book_name=name or None,
        auth=author or None,
        category=_keep_or_clear(category),
        publisher=_keep_or_clear(publisher),
        publish_time=_keep_or_clear(pub_date),
        num_storage=stock or None))


@admin_required
def delete_book_screen():
    print_header("Delete Book")
    bid = prompt("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("Book not found.")
        return
    if not confirm(f"Delete '{book['BookName']}' (ID {bid})? Only books without circulation records can be removed."):
        print("Deletion cancelled.")
        return
    _show(book_service.delete_book(bid))


def book_management_menu():
    @admin_required
    def _guard():
        Menu("Book Management", [
            ("a", "Add a new book", add_book_screen),
            ("e", "Edit book information", edit_book_screen),
            ("d", "Delete a book", delete_book_screen),
            ("s", "Search books", query_menu),
            ("i", "Book status and circulation", book_status_screen),
        ], back_label="Back").run()
    _guard()


def circulation_menu():
    @admin_required
    def _guard():
        Menu("Circulation Management", [
            ("b", "Borrow for a reader", borrow_screen),
            ("t", "Return for a reader", return_screen),
            ("v", "Reserve for a reader", reserve_screen),
            ("l", "List all active loans", active_loans_screen),
            ("h", "Reader circulation history", my_history_screen),
        ], back_label="Back").run()
    _guard()


# ---------------------------------------------------------------- administrator: statistics

@admin_required
def summary_screen():
    print_header("System Summary")
    summary = stats_service.get_summary()
    print(f"  Total books           : {summary['total_books']}")
    print(f"  Total users           : {summary['total_users']}")
    print(f"  Current loans         : {summary['active_loans']}")
    print(f"  Current reservations  : {summary['active_reservations']}")
    print(f"  Copies available      : {summary['available_copies']}")


@admin_required
def low_stock_screen():
    print_header(f"Books With Insufficient Stock (fewer than {LOW_STOCK_THRESHOLD} copies)")
    _print_table(stats_service.get_low_stock_books(), LOW_STOCK_COLUMNS)


@admin_required
def frequency_screen():
    print_header("Circulation Frequency (most circulated first)")
    _print_table(stats_service.get_circulation_frequency(), FREQUENCY_COLUMNS)


@admin_required
def charts_screen():
    print_header("Generate Statistical Charts")
    paths = stats_service.generate_charts()
    if not paths:
        print("No charts were generated (there may be no data yet, or matplotlib is unavailable).")
        return
    for path in paths:
        print(f"  Saved: {path}")


def statistics_menu():
    @admin_required
    def _guard():
        Menu("System Statistics", [
            ("s", "Summary", summary_screen),
            ("l", "Low-stock books", low_stock_screen),
            ("f", "Circulation frequency", frequency_screen),
            ("c", "Generate charts (PNG)", charts_screen),
        ], back_label="Back").run()
    _guard()


# ---------------------------------------------------------------- administrator: data

@admin_required
def export_users_screen():
    print_header("Export Users")
    fmt = prompt("Format (csv/json)", _format_check, allow_empty=True) or "csv"
    _report_file(data_service.export_users(fmt), "Users exported")


@admin_required
def export_books_screen():
    print_header("Export Books")
    fmt = prompt("Format (json/csv)", _format_check, allow_empty=True) or "json"
    _report_file(data_service.export_books(fmt), "Books exported")


@admin_required
def import_users_screen():
    print_header("Import Users")
    print("Supported files: .json (list of users) or .csv with headers StudentId,Name,Password,tel,IsAdmin.")
    path = prompt("Path to the users file", _require_text("File path"))
    if not confirm("Import users from this file?"):
        print("Import cancelled.")
        return
    ok, message = data_service.import_users(path)
    print(message if ok else f"Import failed: {message}")


@admin_required
def import_books_screen():
    print_header("Import Books")
    print("Supported files: .json (list of books) or .csv with headers BookId,BookName,Auth,Category,"
          "Publisher,PublishTime,NumStorage.")
    path = prompt("Path to the books file", _require_text("File path"))
    if not confirm("Import books from this file?"):
        print("Import cancelled.")
        return
    ok, message = data_service.import_books(path)
    print(message if ok else f"Import failed: {message}")


@admin_required
def backup_now_screen():
    print_header("Create Backup")
    path = backup_manager.create_backup()
    if path:
        print(f"Backup created: {path}")
    else:
        print("Backup failed. Check the log for details.")


@admin_required
def list_backups_screen():
    print_header("Available Backups")
    backups = backup_manager.list_backups()
    if not backups:
        print(f"No backup files found in {FILE_PATHS['backup_dir']}")
        return
    for number, path in enumerate(backups, start=1):
        print(f"  {number}. {os.path.basename(path)}")


@admin_required
def restore_backup_screen():
    print_header("Restore From Backup")
    backups = backup_manager.list_backups()
    if backups:
        for number, path in enumerate(backups, start=1):
            print(f"  {number}. {os.path.basename(path)}")
    else:
        print(f"No backup files found in {FILE_PATHS['backup_dir']}")
    choice = prompt("Enter a backup number or a full file path", _require_text("Backup selection"))
    if choice.isdigit() and 1 <= int(choice) <= len(backups):
        path = backups[int(choice) - 1]
    else:
        path = choice
    if not confirm("Restoring overwrites the current database. Continue?"):
        print("Restore cancelled.")
        return
    if backup_manager.restore_backup(path):
        print("Restore completed successfully.")
    else:
        print("Restore failed: the file is missing, unreadable or not a valid library backup.")


def data_menu():
    @admin_required
    def _guard():
        Menu("Data Import / Export and Backup", [
            ("e", "Export users (CSV/JSON)", export_users_screen),
            ("x", "Export books (JSON/CSV)", export_books_screen),
            ("i", "Import users (JSON/CSV)", import_users_screen),
            ("m", "Import books (JSON/CSV)", import_books_screen),
            ("k", "Create backup now", backup_now_screen),
            ("r", "Restore from backup", restore_backup_screen),
            ("l", "List backups", list_backups_screen),
        ], back_label="Back").run()
    _guard()


# ---------------------------------------------------------------- administrator menu

def build_admin_menu():
    return Menu("Administrator Menu", [
        ("u", "User management", user_management_menu),
        ("b", "Book management", book_management_menu),
        ("c", "Circulation management", circulation_menu),
        ("s", "System statistics", statistics_menu),
        ("d", "Data import/export and backup", data_menu),
        ("r", "Regular user functions", regular_functions_menu),
    ], back_label="Logout")
