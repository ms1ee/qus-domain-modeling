"""Command-line menus and the handlers behind every menu option."""
import datetime
import getpass
import os

from cli.console import (
    Menu,
    MenuItem,
    ask,
    ask_password,
    confirm,
    pause,
    print_cancelled,
    print_error,
    print_header,
    print_info,
    print_success,
    print_table,
)
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.import_export_service import import_export_service
from services.statistics_service import statistics_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.database import db_manager
from utils.validators import clean_text, validator

SEARCH_OPTIONS = {
    "1": ("title", "Title keyword (partial match)"),
    "2": ("author", "Author name (exact match)"),
    "3": ("category", "Category (exact match)"),
    "4": ("id", "Book ID (exact match)"),
    "5": ("publisher", "Publisher (exact match)"),
}

BOOK_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"),
    ("Category", "Category"), ("Publisher", "Publisher"),
    ("NumCanBorrow", "Available"), ("NumStorage", "Stock"), ("NumBookinged", "Reserved"),
]

USER_COLUMNS = [
    ("StudentId", "Student ID"), ("Name", "Name"), ("IsAdmin", "Admin"),
    ("tel", "Contact"), ("CreateTime", "Created"),
]


# ----- shared helpers ----------------------------------------------------
def _result(ok, message):
    if ok:
        print_success(message)
    else:
        print_error(message)
    pause()


def _open_menu(menu):
    """Open a sub-menu. Its exit status is handled by the parent menu."""
    menu.show()
    return None


def _require_login():
    if not auth_service.is_logged_in():
        print_error("Authentication required. Please log in first.")
        pause()
        return None
    return auth_service.current_user


def _require_admin():
    if not auth_service.is_admin():
        print_error("Administrator permission is required for this function.")
        pause()
        return False
    return True


def _print_book_detail(book):
    rows = [
        ("Book ID", "BookId"), ("Title", "BookName"), ("Author", "Auth"),
        ("Category", "Category"), ("Publisher", "Publisher"),
        ("Publication date", "PublishTime"), ("Stock quantity", "NumStorage"),
        ("Available", "NumCanBorrow"), ("Reserved", "NumBookinged"),
    ]
    for label, key in rows:
        value = book.get(key)
        print(f"  {label:<18}: {value if value not in (None, '') else '-'}")


def _check_new_student_id(value):
    ok, msg = validator.validate_student_id(value)
    if not ok:
        return ok, msg
    if user_service.get_user_by_id(value) is not None:
        return False, f"Student ID {value} already exists."
    return True, ""


def _check_new_book_id(value):
    return book_service.add_book_record_check(value)


def _collect_new_user():
    sid = ask("Student ID (letters/digits, 1-20 chars)", _check_new_student_id)
    if sid is None:
        return None
    name = ask("Name (1-20 chars)", validator.validate_name)
    if name is None:
        return None
    password = ask_password("Password (6-32 characters)", confirm=True)
    if password is None:
        return None
    tel = ask("Contact (phone or email)", validator.validate_tel, optional=True)
    if tel is None:
        return None
    return sid, name, password, tel


def _default_export(name, extension):
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{extension}")


# ----- main menu: login, registration, info, help ------------------------
def handle_login():
    print_header("User Login")
    sid = ask("Student ID", validator.validate_student_id)
    if sid is None:
        print_cancelled()
        pause()
        return None
    password = getpass.getpass("Password (hidden): ")
    ok, message = auth_service.login(sid, password)
    if not ok:
        print_error(message)
        pause()
        return None
    print_success(message)
    if auth_service.is_admin():
        print_info("Logged in with administrator privileges.")
        _open_menu(build_admin_menu())
    else:
        _open_menu(build_user_menu(back_label="Logout"))
    auth_service.logout()
    print_info("You have logged out.")
    pause()
    return None


def handle_register():
    print_header("New Account Registration")
    data = _collect_new_user()
    if data is None:
        print_cancelled()
        pause()
        return None
    ok, message = user_service.register_user(*data)
    _result(ok, message)
    return None


def handle_system_info():
    print_header("System Information")
    connected = db_manager.test_connection()
    totals = statistics_service.get_totals()
    print(f"  Database mode      : {db_mode_manager.current_mode}")
    print(f"  Database file      : {db_manager.db_path}")
    print(f"  Connection status  : {'OK' if connected else 'FAILED'}")
    print(f"  Total books        : {totals['books']}")
    print(f"  Total users        : {totals['users']}")
    print(f"  Active loans       : {totals['active_loans']}")
    print(f"  Reservations       : {totals['reservations']}")
    print(f"  Loan period (days) : {LOAN_PERIOD_DAYS}")
    print(f"  Log file           : {FILE_PATHS['log_file']}")
    print(f"  Backup directory   : {FILE_PATHS['backup_dir']}")
    print(f"  Chart directory    : {FILE_PATHS['charts_dir']}")
    pause()
    return None


# ----- regular user functions ---------------------------------------------
def handle_borrow():
    user = _require_login()
    if user is None:
        return None
    bid = ask("Book ID to borrow", validator.validate_book_id)
    if bid is None:
        print_cancelled()
        pause()
        return None
    ok, message = borrow_service.borrow_book(user["StudentId"], bid)
    _result(ok, message)
    return None


def handle_return():
    user = _require_login()
    if user is None:
        return None
    bid = ask("Book ID to return", validator.validate_book_id)
    if bid is None:
        print_cancelled()
        pause()
        return None
    ok, message = borrow_service.return_book(user["StudentId"], bid)
    _result(ok, message)
    return None


def handle_reserve():
    user = _require_login()
    if user is None:
        return None
    bid = ask("Book ID to reserve", validator.validate_book_id)
    if bid is None:
        print_cancelled()
        pause()
        return None
    ok, message = borrow_service.reserve_book(user["StudentId"], bid)
    _result(ok, message)
    return None


def handle_search():
    print_header("Search Books")
    print("  1) Title (partial)   2) Author   3) Category   4) Book ID   5) Publisher")
    choice = ask("Search type (1-5)", lambda v: (v in SEARCH_OPTIONS, "Enter a number from 1 to 5."))
    if choice is None:
        print_cancelled()
        pause()
        return None
    mode, label = SEARCH_OPTIONS[choice]
    keyword = ask(f"Enter {label}")
    if keyword is None:
        print_cancelled()
        pause()
        return None
    results = book_service.search_books(mode, keyword)
    print_table(results, BOOK_COLUMNS)
    pause()
    return None


def handle_book_status():
    print_header("Book Status")
    bid = ask("Book ID", validator.validate_book_id)
    if bid is None:
        print_cancelled()
        pause()
        return None
    status = book_service.get_book_status(bid)
    if status is None:
        print_error(f"Book {bid} was not found.")
        pause()
        return None
    _print_book_detail(status["book"])
    print(f"  Total historical loans: {status['total_loans']}")
    print("\nCurrent loans:")
    print_table(status["loans"], [("StudentId", "Student ID"), ("Name", "Name"), ("BorrowTime", "Borrowed")])
    print("\nReservation queue:")
    print_table(status["reservations"], [("QueueNumber", "Queue #"), ("StudentId", "Student ID"), ("Name", "Name")])
    pause()
    return None


def handle_my_history():
    user = _require_login()
    if user is None:
        return None
    records = borrow_service.get_user_records(user["StudentId"])
    print_header("Currently Borrowed")
    print_table(records["borrowed"], [
        ("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
        ("DueDate", "Due date"), ("Overdue", "Overdue"),
    ])
    print_header("Reservations")
    print_table(records["reserved"], [("BookId", "Book ID"), ("BookName", "Title"), ("QueueNumber", "Queue #")])
    print_header("Past Records (Returned)")
    print_table(records["past"], [
        ("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("ReturnTime", "Returned"),
    ])
    pause()
    return None


def handle_change_password():
    user = _require_login()
    if user is None:
        return None
    print_header("Change Password")
    old = getpass.getpass("Current password (hidden): ")
    new = ask_password("New password (6-32 characters)", confirm=True)
    if new is None:
        print_cancelled()
        pause()
        return None
    ok, message = auth_service.change_password(old, new)
    _result(ok, message)
    return None


# ----- administrator: book management -------------------------------------
def handle_add_book():
    if not _require_admin():
        return None
    print_header("Add New Book")
    prompts = [
        ("book_id", "Book ID (ISBN recommended, 1-30 chars)", _check_new_book_id, False),
        ("title", "Book title (1-30 chars)", validator.validate_book_name, False),
        ("author", "Author (1-20 chars)", validator.validate_author, False),
        ("category", "Category (1-10 chars)", validator.validate_category, True),
        ("publisher", "Publisher (1-30 chars)", validator.validate_publisher, True),
        ("publish_time", "Publication date (YYYY-MM-DD)", validator.validate_date, True),
        ("stock", "Stock quantity (non-negative integer)", validator.validate_stock, False),
    ]
    values = {}
    for key, label, check, optional in prompts:
        value = ask(label, check, optional=optional)
        if value is None:
            print_cancelled()
            pause()
            return None
        values[key] = value
    ok, message = book_service.add_book(
        values["title"], values["book_id"], values["author"],
        values["category"] or None, values["publisher"] or None,
        values["publish_time"] or None, int(values["stock"]),
    )
    _result(ok, message)
    return None


def handle_update_book():
    if not _require_admin():
        return None
    print_header("Update Book Information")
    bid = ask("Book ID", validator.validate_book_id)
    if bid is None:
        print_cancelled()
        pause()
        return None
    book = book_service.get_book_by_id(bid)
    if book is None:
        print_error(f"Book {bid} was not found.")
        pause()
        return None
    _print_book_detail(book)
    fields = {
        "1": ("BookName", "title", validator.validate_book_name),
        "2": ("Auth", "author", validator.validate_author),
        "3": ("Category", "category", validator.validate_category),
        "4": ("Publisher", "publisher", validator.validate_publisher),
        "5": ("PublishTime", "publication date (YYYY-MM-DD)", validator.validate_date),
        "6": ("NumStorage", "stock quantity", validator.validate_stock),
    }
    print("  Fields: 1) Title  2) Author  3) Category  4) Publisher  5) Publication date  6) Stock quantity")
    choice = ask("Select field number (1-6)", lambda v: (v in fields, "Enter a number from 1 to 6."))
    if choice is None:
        print_cancelled()
        pause()
        return None
    column, label, check = fields[choice]
    value = ask(f"New {label}", check)
    if value is None:
        print_cancelled()
        pause()
        return None
    ok, message = book_service.update_book(bid, **{column: value})
    _result(ok, message)
    return None


def handle_delete_book():
    if not _require_admin():
        return None
    print_header("Delete Book")
    bid = ask("Book ID", validator.validate_book_id)
    if bid is None:
        print_cancelled()
        pause()
        return None
    book = book_service.get_book_by_id(bid)
    if book is None:
        print_error(f"Book {bid} was not found.")
        pause()
        return None
    _print_book_detail(book)
    if not confirm(f"Permanently delete book {bid}?"):
        print_info("Deletion cancelled.")
        pause()
        return None
    ok, message = book_service.delete_book(bid)
    _result(ok, message)
    return None


def handle_list_books():
    if not _require_admin():
        return None
    print_header("All Books")
    print_table(book_service.get_all_books(), BOOK_COLUMNS)
    pause()
    return None


# ----- administrator: user management ------------------------------------
def handle_admin_register_user():
    if not _require_admin():
        return None
    print_header("Register New User")
    data = _collect_new_user()
    if data is None:
        print_cancelled()
        pause()
        return None
    ok, message = user_service.register_user(*data)
    print_success(message) if ok else print_error(message)
    if ok and confirm("Grant administrator rights to this user?"):
        ok2, msg2 = user_service.set_admin_flag(data[0], True)
        print_success(msg2) if ok2 else print_error(msg2)
    pause()
    return None


def handle_list_users():
    if not _require_admin():
        return None
    print_header("All Users")
    print_table(user_service.get_all_users(), USER_COLUMNS)
    pause()
    return None


def handle_view_user():
    if not _require_admin():
        return None
    print_header("View User")
    sid = ask("Student ID", validator.validate_student_id)
    if sid is None:
        print_cancelled()
        pause()
        return None
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
    else:
        for label, key in [("Student ID", "StudentId"), ("Name", "Name"), ("Admin", "IsAdmin"),
                           ("Contact", "tel"), ("Created", "CreateTime"), ("Updated", "UpdateTime")]:
            print(f"  {label:<12}: {user.get(key) or '-'}")
    pause()
    return None


def handle_update_user():
    if not _require_admin():
        return None
    print_header("Update User")
    sid = ask("Student ID", validator.validate_student_id)
    if sid is None:
        print_cancelled()
        pause()
        return None
    if user_service.get_user_by_id(sid) is None:
        print_error("User not found.")
        pause()
        return None
    choice = ask("Field: 1) Name  2) Contact  3) Password", lambda v: (v in ("1", "2", "3"), "Enter 1, 2 or 3."))
    if choice is None:
        print_cancelled()
        pause()
        return None
    if choice == "1":
        value = ask("New name", validator.validate_name)
        if value is None:
            print_cancelled()
            pause()
            return None
        ok, message = user_service.update_user(sid, name=value)
    elif choice == "2":
        value = ask("New contact (phone or email)", validator.validate_tel)
        if value is None:
            print_cancelled()
            pause()
            return None
        ok, message = user_service.update_user(sid, tel=value)
    else:
        value = ask_password("New password (6-32 characters)", confirm=True)
        if value is None:
            print_cancelled()
            pause()
            return None
        ok, message = user_service.update_user(sid, password=value)
    _result(ok, message)
    return None


def handle_delete_user():
    if not _require_admin():
        return None
    print_header("Delete User")
    sid = ask("Student ID", validator.validate_student_id)
    if sid is None:
        print_cancelled()
        pause()
        return None
    if user_service.get_user_by_id(sid) is None:
        print_error("User not found.")
        pause()
        return None
    if not confirm(f"Permanently delete user {sid}?"):
        print_info("Deletion cancelled.")
        pause()
        return None
    ok, message = user_service.delete_user(sid)
    _result(ok, message)
    return None


def handle_change_role():
    if not _require_admin():
        return None
    print_header("Change User Permission")
    sid = ask("Student ID", validator.validate_student_id)
    if sid is None:
        print_cancelled()
        pause()
        return None
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
        pause()
        return None
    current = "administrator" if int(user.get("IsAdmin") or 0) == 1 else "regular user"
    print_info(f"Current role of {sid}: {current}")
    choice = ask("New role: 1) Administrator  0) Regular user", lambda v: (v in ("0", "1"), "Enter 0 or 1."))
    if choice is None:
        print_cancelled()
        pause()
        return None
    if not confirm(f"Change role of {sid} to {'administrator' if choice == '1' else 'regular user'}?"):
        print_info("Change cancelled.")
        pause()
        return None
    ok, message = user_service.set_admin_flag(sid, choice == "1")
    _result(ok, message)
    return None


# ----- administrator: circulation management ------------------------------
def handle_active_loans():
    if not _require_admin():
        return None
    print_header("Active Loans")
    print_table(borrow_service.get_active_loans(), [
        ("StudentId", "Student ID"), ("Name", "Name"), ("BookId", "Book ID"),
        ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("DueDate", "Due date"), ("Overdue", "Overdue"),
    ])
    pause()
    return None


def handle_overdue_loans():
    if not _require_admin():
        return None
    print_header("Overdue Loans")
    overdue = [row for row in borrow_service.get_active_loans() if row["Overdue"] == "Yes"]
    print_table(overdue, [
        ("StudentId", "Student ID"), ("Name", "Name"), ("BookId", "Book ID"),
        ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("DueDate", "Due date"),
    ])
    pause()
    return None


def handle_reservation_queues():
    if not _require_admin():
        return None
    print_header("Reservation Queues")
    print_table(borrow_service.get_reservation_queues(), [
        ("BookId", "Book ID"), ("BookName", "Title"), ("QueueNumber", "Queue #"),
        ("StudentId", "Student ID"), ("Name", "Name"),
    ])
    pause()
    return None


# ----- administrator: statistics ------------------------------------------
def handle_totals():
    if not _require_admin():
        return None
    print_header("System Totals")
    totals = statistics_service.get_totals()
    print(f"  Total books        : {totals['books']}")
    print(f"  Total users        : {totals['users']}")
    print(f"  Current loans      : {totals['active_loans']}")
    print(f"  Reservations       : {totals['reservations']}")
    pause()
    return None


def handle_low_stock():
    if not _require_admin():
        return None
    print_header("Books With Insufficient Stock (fewer than 3 copies)")
    print_table(statistics_service.get_low_stock_books(), [
        ("BookName", "Title"), ("BookId", "Book ID"), ("NumStorage", "Stock quantity"),
    ])
    pause()
    return None


def handle_frequency():
    if not _require_admin():
        return None
    print_header("Circulation Frequency")
    print_table(statistics_service.get_circulation_frequency(), [
        ("BookId", "Book ID"), ("BookName", "Title"), ("Frequency", "Times circulated"),
    ])
    pause()
    return None


def handle_charts():
    if not _require_admin():
        return None
    print_header("Generate Statistical Charts")
    paths = chart_generator.generate_all()
    if paths:
        for path in paths:
            print_success(f"Chart saved: {path}")
    else:
        print_error("No charts could be generated. Check that matplotlib is installed and see the log.")
    pause()
    return None


# ----- administrator: data management -------------------------------------
def handle_export_users():
    if not _require_admin():
        return None
    ok, message = import_export_service.export_users_csv(_default_export("users", "csv"))
    _result(ok, message)
    return None


def handle_export_books():
    if not _require_admin():
        return None
    ok, message = import_export_service.export_books_json(_default_export("books", "json"))
    _result(ok, message)
    return None


def handle_import_users():
    if not _require_admin():
        return None
    print_header("Import Users")
    print_info("Each record needs StudentId, Name and a plain-text Password. Supported: .json or .csv")
    path = ask("Path to user data file")
    if path is None:
        print_cancelled()
        pause()
        return None
    ok, message = import_export_service.import_users(path)
    _result(ok, message)
    return None


def handle_import_books():
    if not _require_admin():
        return None
    print_header("Import Books")
    print_info("Fields: BookName, BookId, Auth, Category, Publisher, PublishTime, NumStorage")
    path = ask("Path to book data file (.json or .csv)")
    if path is None:
        print_cancelled()
        pause()
        return None
    ok, message = import_export_service.import_books(path)
    _result(ok, message)
    return None


def handle_backup_now():
    if not _require_admin():
        return None
    ok, message = backup_service.create_backup()
    _result(ok, message)
    return None


def handle_list_backups():
    if not _require_admin():
        return None
    print_header("Available Backups")
    backups = backup_service.list_backups()
    if not backups:
        print_info("No backups found.")
    for path in backups:
        print(f"  {os.path.basename(path)}")
    pause()
    return None


def handle_restore_backup():
    if not _require_admin():
        return None
    print_header("Restore Database From Backup")
    backups = backup_service.list_backups()
    for path in backups:
        print(f"  {os.path.basename(path)}")
    name = ask("Backup file name or full path")
    if name is None:
        print_cancelled()
        pause()
        return None
    path = name if os.path.isabs(name) or os.path.dirname(name) else os.path.join(FILE_PATHS["backup_dir"], name)
    print_error("WARNING: restoring replaces all current data.") if False else print_info(
        "WARNING: restoring replaces all current data.")
    if not confirm("Restore the database from this backup?"):
        print_info("Restore cancelled.")
        pause()
        return None
    ok, message = backup_service.restore_backup(path)
    _result(ok, message)
    return None


# ----- help --------------------------------------------------------------
def handle_help_input_formats():
    print_header("Input Format Instructions")
    print("  Student ID : 1-20 letters or digits, no special characters.")
    print("  Password   : 6-32 characters (hidden while typing).")
    print("  Name       : 1-20 characters; Chinese or English letters, spaces, . ' -")
    print("  Contact    : optional; phone number (digits, + - ( ) spaces) or email address.")
    print("  Book ID    : 1-30 characters; letters, digits and hyphens (ISBN recommended).")
    print("  Title      : 1-30 characters.   Author: 1-20 characters.")
    print("  Category   : optional, 1-10 characters.   Publisher: optional, 1-30 characters.")
    print("  Date       : YYYY-MM-DD (must be a real calendar date).")
    print("  Stock      : non-negative whole number.")
    print("  Type /cancel at any prompt to abort the current operation.")
    pause()
    return None


def handle_help_functions():
    print_header("Function Descriptions")
    print("  Borrow      : borrow an available book (max 5 for users, 10 for administrators).")
    print("  Return      : return a borrowed book; the reservation queue is processed automatically.")
    print("  Reserve     : join the queue for an out-of-stock book.")
    print("  Search      : find books by title, author, category, book ID or publisher.")
    print("  Book status : view details, current loans and the reservation queue of a book.")
    print("  My history  : view your current loans, reservations and past records.")
    print("  Admin only  : user management, book management, circulation management,")
    print("                statistics and charts, import/export, backup and restore.")
    print(f"  Loan period : {LOAN_PERIOD_DAYS} days; overdue items are flagged automatically.")
    pause()
    return None


def handle_help_shortcuts():
    print_header("Shortcut Keys")
    print("  Each menu option can be selected by its number or by the shortcut letter shown.")
    print("  0 or q : go back to the previous menu (or log out from the main user menu).")
    print("  ?      : show a short shortcut hint.")
    print("  /cancel: abort any input prompt.")
    print("  Ctrl+C : exit the program immediately.")
    pause()
    return None


# ----- menu builders -----------------------------------------------------
def build_help_menu():
    return Menu("Help", [
        MenuItem("Input format instructions", "f", handle_help_input_formats),
        MenuItem("Function descriptions", "d", handle_help_functions),
        MenuItem("Shortcut keys", "k", handle_help_shortcuts),
    ], back_label="Back to main menu")


def build_book_menu():
    return Menu("Book Management", [
        MenuItem("Add book", "a", handle_add_book),
        MenuItem("Update book", "u", handle_update_book),
        MenuItem("Delete book", "d", handle_delete_book),
        MenuItem("Search books", "s", handle_search),
        MenuItem("Book status", "t", handle_book_status),
        MenuItem("List all books", "l", handle_list_books),
    ], back_label="Back to administrator menu")


def build_user_management_menu():
    return Menu("User Management", [
        MenuItem("Register new user", "r", handle_admin_register_user),
        MenuItem("List users", "l", handle_list_users),
        MenuItem("View user", "v", handle_view_user),
        MenuItem("Update user", "e", handle_update_user),
        MenuItem("Delete user", "x", handle_delete_user),
        MenuItem("Change permission (role)", "p", handle_change_role),
    ], back_label="Back to administrator menu")


def build_circulation_menu():
    return Menu("Circulation Management", [
        MenuItem("List active loans", "l", handle_active_loans),
        MenuItem("List overdue loans", "o", handle_overdue_loans),
        MenuItem("Reservation queues", "r", handle_reservation_queues),
    ], back_label="Back to administrator menu")


def build_statistics_menu():
    return Menu("System Statistics", [
        MenuItem("Totals (books, users, loans, reservations)", "t", handle_totals),
        MenuItem("Books with insufficient stock", "w", handle_low_stock),
        MenuItem("Circulation frequency", "f", handle_frequency),
        MenuItem("Generate statistical charts (PNG)", "c", handle_charts),
    ], back_label="Back to administrator menu")


def build_data_menu():
    return Menu("Data Import/Export and Backup", [
        MenuItem("Export users (CSV)", "e", handle_export_users),
        MenuItem("Export books (JSON)", "j", handle_export_books),
        MenuItem("Import users (JSON/CSV)", "i", handle_import_users),
        MenuItem("Import books (JSON/CSV)", "m", handle_import_books),
        MenuItem("Create backup now", "b", handle_backup_now),
        MenuItem("List backups", "l", handle_list_backups),
        MenuItem("Restore from backup", "r", handle_restore_backup),
    ], back_label="Back to administrator menu")


def build_user_menu(back_label="Back"):
    return Menu("User Menu", [
        MenuItem("Borrow book", "b", handle_borrow),
        MenuItem("Return book", "t", handle_return),
        MenuItem("Reserve book", "v", handle_reserve),
        MenuItem("Search books", "s", handle_search),
        MenuItem("Book status", "d", handle_book_status),
        MenuItem("My circulation history", "m", handle_my_history),
        MenuItem("Change password", "p", handle_change_password),
    ], back_label=back_label)


def build_admin_menu():
    return Menu("Administrator Menu", [
        MenuItem("User management", "u", lambda: _open_menu(build_user_management_menu())),
        MenuItem("Book management", "k", lambda: _open_menu(build_book_menu())),
        MenuItem("Circulation management", "c", lambda: _open_menu(build_circulation_menu())),
        MenuItem("System statistics", "n", lambda: _open_menu(build_statistics_menu())),
        MenuItem("Data import/export and backup", "e", lambda: _open_menu(build_data_menu())),
        MenuItem("Regular user functions", "f", lambda: _open_menu(build_user_menu(back_label="Back"))),
    ], back_label="Logout")


def build_main_menu():
    return Menu("Library Management System - Main Menu", [
        MenuItem("Log in", "l", handle_login),
        MenuItem("Register new account", "r", handle_register),
        MenuItem("System information", "i", handle_system_info),
        MenuItem("Help", "h", lambda: _open_menu(build_help_menu())),
        MenuItem("Exit system", "x", lambda: "exit"),
    ], back_label="Exit system")
