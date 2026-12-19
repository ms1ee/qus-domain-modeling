"""Interactive screens and the multi-level menu tree."""
import os

from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS, LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD, MAX_BORROW_LIMIT, MAX_RESERVATION_QUEUE
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui.console import (
    ask,
    ask_optional,
    ask_password,
    ask_valid,
    confirm,
    pause,
    print_rows,
    print_title,
    show_result,
)
from ui.menu import Menu, MenuItem
from utils.backup import backup_manager
from utils.database import db_manager, describe_tables
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"), ("Category", "Category"),
    ("Publisher", "Publisher"), ("PublishTime", "Published"), ("NumStorage", "Stock"),
    ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved"),
]
USER_COLUMNS = [("StudentId", "Student ID"), ("Name", "Name"), ("role", "Role"), ("tel", "Contact")]
LOAN_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
    ("DueDate", "Due"), ("Overdue", "Overdue"),
]


def _print_books(books):
    print_rows([b.to_dict() for b in books], BOOK_COLUMNS)


def _current_student_id():
    return auth_service.current_user.student_id


# ---------------------------------------------------------------- main level -----------
def main_menu():
    Menu(
        "MAIN MENU - Library Management System",
        [
            MenuItem("1", "l", "Login", login_screen),
            MenuItem("2", "r", "Register a new account", register_screen),
            MenuItem("3", "i", "System information", system_info_screen),
            MenuItem("4", "h", "Help", help_screen),
        ],
        back_label="Exit system",
    ).run()


def login_screen():
    print_title("LOGIN")
    sid = ask_valid("Student ID", validator.validate_student_id)
    pwd = ask_password("Password")
    ok, msg = auth_service.login(sid, pwd)
    print(msg)
    if not ok:
        pause()
        return False
    try:
        if auth_service.current_user.is_administrator:
            admin_menu()
        else:
            user_menu()
    finally:
        if auth_service.current_user is not None:
            auth_service.logout()
            print("You have been logged out.")
            pause()
    return False


def _ask_new_password():
    while True:
        first = ask_password("Password")
        ok, msg = validator.validate_password(first)
        if not ok:
            print(f"  Invalid input: {msg}")
            continue
        second = ask_password("Confirm password")
        if first != second:
            print("  Passwords do not match. Please try again.")
            continue
        return first


def register_screen():
    print_title("USER REGISTRATION")
    print("Please provide your student ID, name, password and contact details.")
    sid = ask_valid("Student ID", validator.validate_student_id)
    name = ask_valid("Name (1-20 characters)", validator.validate_name)
    pwd = _ask_new_password()
    tel = ask_optional("Contact (phone or email, optional)", validator.validate_tel)
    ok, msg = user_service.register_user(sid, name, pwd, tel)
    show_result(ok, msg)
    return False


def system_info_screen():
    print_title("SYSTEM INFORMATION")
    print(f"Database mode : {db_mode_manager.mode}")
    print(f"Database file : {db_manager.db_path}")
    print(f"Connection    : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"Log file      : {FILE_PATHS['log_file']}")
    print(f"Chart folder  : {FILE_PATHS['chart_dir']}")
    print(f"Backup folder : {FILE_PATHS['backup_dir']}")
    print("Table structures:")
    for table, columns in describe_tables().items():
        print(f"  {table}:")
        for col in columns:
            flag = " (PK)" if col["pk"] else ""
            print(f"    {col['name']:<14} {col['type']:<14}{flag}")
    pause()


# ---------------------------------------------------------------- help -----------------
def help_screen():
    Menu(
        "HELP",
        [
            MenuItem("1", "i", "Input format instructions", input_help_screen),
            MenuItem("2", "f", "Function descriptions", function_help_screen),
            MenuItem("3", "k", "Shortcut keys", shortcut_help_screen),
        ],
        back_label="Back to previous menu",
    ).run()
    return False


def input_help_screen():
    print_title("INPUT FORMAT INSTRUCTIONS")
    print("""  Student ID : 1-20 letters or digits, no spaces or special characters.
  Name       : 1-20 characters, Chinese or English letters, spaces, dots, hyphens.
  Password   : required, up to 64 characters (stored as an MD5 hash).
  Contact    : optional, up to 30 characters, phone number or email address.
  Book ID    : 1-30 letters, digits or hyphens (ISBN recommended).
  Title      : 1-30 characters; Author: 1-20; Category: up to 10; Publisher: up to 30.
  Dates      : YYYY-MM-DD, e.g. 2024-05-31 (must be a real calendar date).
  Stock      : non-negative whole number.
  Optional fields may be left blank. In update forms, '-' clears an optional field.
  Type /cancel at any prompt to abort the current operation.""")
    pause()


def function_help_screen():
    print_title("FUNCTION DESCRIPTIONS")
    print(f"""  Regular users:
    Borrow / Return : borrow or return a book (max {MAX_BORROW_LIMIT} books, {LOAN_PERIOD_DAYS}-day loan).
    Reserve         : join the queue for a book that is out of stock (max {MAX_RESERVATION_QUEUE} people).
    Search / Status : search the catalogue and view a book's circulation status.
    History         : see currently borrowed books, reservations and past records.
  Administrators:
    User management : list, add, update, delete users and change permissions.
    Book management : add, update, delete (with confirmation), search and list books.
    Circulation     : view active and overdue loans; borrow or return on behalf of users.
    Statistics      : totals, low-stock books (< {LOW_STOCK_THRESHOLD} copies), circulation ranking, PNG charts.
    Data            : export users (CSV) and books (JSON/CSV); import users and books (JSON/CSV);
                      create and restore backups; view the system log.""")
    pause()


def shortcut_help_screen():
    print_title("SHORTCUT KEYS")
    print("""  Every menu entry has a number and a letter shortcut, e.g. '1' or 'b' for Borrow.
  0 or b : back to the previous menu (or logout / exit at the top level)
  h      : shortcut for Help where available
  /cancel: abort the current operation at any input prompt
  Ctrl+C : cancel the current operation (returns to the menu)""")
    pause()


# ---------------------------------------------------------------- regular user ---------
def user_menu(embedded=False):
    user = auth_service.current_user
    items = [
        MenuItem("1", "b", "Borrow a book", borrow_screen),
        MenuItem("2", "r", "Return a book", return_screen),
        MenuItem("3", "v", "Reserve an out-of-stock book", reserve_screen),
        MenuItem("4", "c", "Cancel a reservation", cancel_reservation_screen),
        MenuItem("5", "s", "Search books", search_books_screen),
        MenuItem("6", "m", "My circulation history", my_history_screen),
        MenuItem("7", "t", "Book status query", lambda: book_status_screen(False)),
        MenuItem("8", "h", "Help", help_screen),
    ]
    if not embedded:
        items.append(MenuItem("9", "o", "Logout", lambda: True))
    Menu(
        f"USER MENU - {user.name} ({user.student_id})",
        items,
        back_label="Back" if embedded else "Logout",
    ).run()


def borrow_screen():
    print_title("BORROW A BOOK")
    bid = ask_valid("Book ID", validator.validate_book_id)
    ok, msg = borrow_service.borrow_book(_current_student_id(), bid)
    show_result(ok, msg)
    return False


def return_screen():
    print_title("RETURN A BOOK")
    bid = ask_valid("Book ID", validator.validate_book_id)
    ok, msg = borrow_service.return_book(_current_student_id(), bid)
    show_result(ok, msg)
    return False


def reserve_screen():
    print_title("RESERVE A BOOK")
    bid = ask_valid("Book ID", validator.validate_book_id)
    ok, msg = borrow_service.reserve_book(_current_student_id(), bid)
    show_result(ok, msg)
    return False


def cancel_reservation_screen():
    print_title("CANCEL A RESERVATION")
    bid = ask_valid("Book ID", validator.validate_book_id)
    ok, msg = borrow_service.cancel_reservation(_current_student_id(), bid)
    show_result(ok, msg)
    return False


def search_books_screen():
    print_title("SEARCH BOOKS")
    print("Leave a field blank to skip it. Filled fields must all match.")
    title = ask_optional("Title keyword (fuzzy match)", validator.validate_search_keyword)
    author = ask_optional("Author (exact)", validator.validate_author)
    category = ask_optional("Category (exact)", validator.validate_category)
    publisher = ask_optional("Publisher (exact)", validator.validate_publisher)
    book_id = ask_optional("Book ID (exact)", validator.validate_book_id)
    if all(v is None for v in (title, author, category, publisher, book_id)):
        show_result(False, "Please enter at least one search condition.")
        return False
    books = book_service.search_books(title=title, author=author, category=category,
                                      publisher=publisher, book_id=book_id)
    print(f"\nFound {len(books)} book(s).")
    _print_books(books)
    pause()
    return False


def my_history_screen():
    print_title("MY CIRCULATION HISTORY")
    records = borrow_service.get_user_records(_current_student_id())
    print("\n-- Currently borrowed --")
    print_rows(records["borrowed"], [("BookId", "Book ID"), ("BookName", "Title"),
                                     ("BorrowTime", "Borrowed"), ("DueDate", "Due"), ("Overdue", "Overdue")])
    print("\n-- Reservations (queue) --")
    print_rows(records["reservations"], [("QueueNumber", "Queue #"), ("BookId", "Book ID"),
                                         ("BookName", "Title")])
    print("\n-- Past records (returned) --")
    print_rows(records["history"], [("BookId", "Book ID"), ("BookName", "Title"),
                                    ("BorrowTime", "Borrowed"), ("ReturnTime", "Returned")])
    pause()
    return False


def book_status_screen(show_borrowers=False):
    print_title("BOOK STATUS")
    bid = ask_valid("Book ID", validator.validate_book_id)
    info = borrow_service.get_book_circulation(bid)
    if info is None:
        show_result(False, "Book not found.")
        return False
    book = info["book"]
    fields = [
        ("Book ID", book.book_id), ("Title", book.book_name), ("Author", book.auth),
        ("Category", book.category or "-"), ("Publisher", book.publisher or "-"),
        ("Publish date", book.publish_time or "-"), ("Stock", book.num_storage),
        ("Available", book.num_can_borrow), ("Reservations", book.num_booked),
        ("Total loans ever", info["total_loans"]),
        ("Status", "Available" if book.num_can_borrow > 0 else "Out of stock"),
    ]
    for label, value in fields:
        print(f"  {label:<18}: {value}")
    if show_borrowers:
        print("\nCurrent borrowers:")
        print_rows(info["borrowers"], [("StudentId", "Student ID"), ("Name", "Name"),
                                       ("BorrowTime", "Borrowed"), ("DueDate", "Due"), ("Overdue", "Overdue")])
        print("\nReservation queue:")
        print_rows(info["reservations"], [("QueueNumber", "Queue #"), ("StudentId", "Student ID"),
                                          ("Name", "Name")])
    pause()
    return False


# ---------------------------------------------------------------- administrator --------
def admin_menu():
    Menu(
        "ADMINISTRATOR MENU",
        [
            MenuItem("1", "u", "User management", user_management_menu),
            MenuItem("2", "k", "Book management", book_management_menu),
            MenuItem("3", "c", "Circulation management", circulation_menu),
            MenuItem("4", "s", "System statistics and charts", statistics_menu),
            MenuItem("5", "d", "Data import/export and backup", data_menu),
            MenuItem("6", "f", "Regular user functions", lambda: user_menu(embedded=True)),
            MenuItem("7", "h", "Help", help_screen),
        ],
        back_label="Logout",
    ).run()


def user_management_menu():
    Menu(
        "USER MANAGEMENT",
        [
            MenuItem("1", "l", "List all users", list_users_screen),
            MenuItem("2", "a", "Add a user", add_user_screen),
            MenuItem("3", "e", "Update user information", update_user_screen),
            MenuItem("4", "d", "Delete a user", delete_user_screen),
            MenuItem("5", "p", "Change user permission (role)", change_role_screen),
            MenuItem("6", "h", "Help", help_screen),
        ],
    ).run()


def list_users_screen():
    print_title("ALL USERS")
    users = user_service.get_all_users()
    rows = [{"StudentId": u.student_id, "Name": u.name, "role": u.role_name, "tel": u.tel}
            for u in users]
    print_rows(rows, USER_COLUMNS)
    pause()
    return False


def add_user_screen():
    print_title("ADD A USER")
    sid = ask_valid("Student ID", validator.validate_student_id)
    name = ask_valid("Name (1-20 characters)", validator.validate_name)
    pwd = _ask_new_password()
    tel = ask_optional("Contact (optional)", validator.validate_tel)
    is_admin = confirm("Grant administrator privilege?")
    ok, msg = user_service.create_user_by_admin(sid, name, pwd, tel, is_admin)
    show_result(ok, msg)
    return False


def update_user_screen():
    print_title("UPDATE USER")
    sid = ask_valid("Student ID of the user", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, "User not found.")
        return False
    print(f"Current: {user.name} | {user.role_name} | contact: {user.tel or '-'}")
    print("Leave a field blank to keep its current value.")
    name = ask_optional("New name", validator.validate_name)
    try:
        pwd = ask_password("New password (blank to keep)", allow_empty=True)
    except Exception:
        raise
    tel = ask_optional("New contact ('-' to clear)", validator.validate_tel, clearable=True)
    ok, msg = user_service.update_user(sid, name=name, password=pwd or None, tel=tel)
    show_result(ok, msg)
    return False


def delete_user_screen():
    print_title("DELETE A USER")
    sid = ask_valid("Student ID of the user to delete", validator.validate_student_id)
    if sid == _current_student_id():
        show_result(False, "You cannot delete the account you are logged in with.")
        return False
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, "User not found.")
        return False
    if not confirm(f"Delete user '{user.name}' ({sid})? All their circulation records will be removed"):
        show_result(False, "Deletion cancelled.")
        return False
    ok, msg = user_service.delete_user(sid)
    show_result(ok, msg)
    return False


def change_role_screen():
    print_title("CHANGE USER PERMISSION")
    sid = ask_valid("Student ID of the user", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, "User not found.")
        return False
    print(f"Current role of '{user.name}': {user.role_name}")
    make_admin = confirm("Grant administrator privilege? (answer n for regular user)")
    if sid == _current_student_id() and not make_admin:
        show_result(False, "You cannot remove your own administrator privilege.")
        return False
    ok, msg = user_service.set_user_role(sid, make_admin)
    show_result(ok, msg)
    return False


def book_management_menu():
    Menu(
        "BOOK MANAGEMENT",
        [
            MenuItem("1", "a", "Add a book", add_book_screen),
            MenuItem("2", "e", "Update book information", update_book_screen),
            MenuItem("3", "d", "Delete a book", delete_book_screen),
            MenuItem("4", "s", "Search books", search_books_screen),
            MenuItem("5", "l", "List all books", list_books_screen),
            MenuItem("6", "t", "Book status and circulation", lambda: book_status_screen(True)),
            MenuItem("7", "h", "Help", help_screen),
        ],
    ).run()


def add_book_screen():
    print_title("ADD A BOOK")
    name = ask_valid("Title (1-30 characters)", validator.validate_book_title)
    bid = ask_valid("Book ID (ISBN recommended)", validator.validate_book_id)
    author = ask_valid("Author (1-20 characters)", validator.validate_author)
    category = ask_optional("Category (optional, up to 10)", validator.validate_category)
    publisher = ask_optional("Publisher (optional, up to 30)", validator.validate_publisher)
    publish_time = ask_optional("Publication date (YYYY-MM-DD, optional)", validator.validate_optional_date)
    stock = ask_optional("Stock quantity (default 0)", validator.validate_stock) or "0"
    ok, msg = book_service.add_book(name, bid, author, category, publisher, publish_time, stock)
    show_result(ok, msg)
    return False


def update_book_screen():
    print_title("UPDATE BOOK")
    bid = ask_valid("Book ID", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        show_result(False, "Book not found.")
        return False
    print(f"Current: {book.book_name} | {book.auth} | stock {book.num_storage} | available {book.num_can_borrow}")
    print("Leave a field blank to keep it. Use '-' to clear an optional field.")
    changes = {}
    specs = [
        ("book_name", "Title", validator.validate_book_title, False),
        ("auth", "Author", validator.validate_author, False),
        ("category", "Category", validator.validate_category, True),
        ("publisher", "Publisher", validator.validate_publisher, True),
        ("publish_time", "Publication date (YYYY-MM-DD)", validator.validate_optional_date, True),
        ("num_storage", "Stock quantity", validator.validate_stock, False),
    ]
    for key, prompt, check, clearable in specs:
        value = ask_optional(prompt, check, clearable=clearable)
        if value is not None:
            changes[key] = value
    ok, msg = book_service.update_book(bid, **changes)
    show_result(ok, msg)
    return False


def delete_book_screen():
    print_title("DELETE A BOOK")
    bid = ask_valid("Book ID", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        show_result(False, "Book not found.")
        return False
    if not confirm(f"Delete book '{book.book_name}' ({bid})? Its circulation records will be removed"):
        show_result(False, "Deletion cancelled.")
        return False
    ok, msg = book_service.delete_book(bid)
    show_result(ok, msg)
    return False


def list_books_screen():
    print_title("ALL BOOKS")
    _print_books(book_service.get_all_books())
    pause()
    return False


def circulation_menu():
    Menu(
        "CIRCULATION MANAGEMENT",
        [
            MenuItem("1", "a", "View active loans", active_loans_screen),
            MenuItem("2", "o", "View overdue loans", lambda: active_loans_screen(overdue_only=True)),
            MenuItem("3", "b", "Borrow a book on behalf of a user", borrow_for_user_screen),
            MenuItem("4", "r", "Return a book on behalf of a user", return_for_user_screen),
            MenuItem("5", "s", "Book circulation status", lambda: book_status_screen(True)),
            MenuItem("6", "h", "Help", help_screen),
        ],
    ).run()


def active_loans_screen(overdue_only=False):
    print_title("OVERDUE LOANS" if overdue_only else "ACTIVE LOANS")
    loans = borrow_service.get_active_loans()
    if overdue_only:
        loans = [loan for loan in loans if loan["Overdue"]]
    print_rows(loans, [("StudentId", "Student ID"), ("Name", "Name")] + LOAN_COLUMNS)
    pause()
    return False


def borrow_for_user_screen():
    print_title("BORROW ON BEHALF OF A USER")
    sid = ask_valid("Student ID", validator.validate_student_id)
    bid = ask_valid("Book ID", validator.validate_book_id)
    ok, msg = borrow_service.borrow_book(sid, bid)
    show_result(ok, msg)
    return False


def return_for_user_screen():
    print_title("RETURN ON BEHALF OF A USER")
    sid = ask_valid("Student ID", validator.validate_student_id)
    bid = ask_valid("Book ID", validator.validate_book_id)
    ok, msg = borrow_service.return_book(sid, bid)
    show_result(ok, msg)
    return False


def statistics_menu():
    Menu(
        "SYSTEM STATISTICS",
        [
            MenuItem("1", "s", "Summary totals", summary_screen),
            MenuItem("2", "l", "Low-stock books", low_stock_screen),
            MenuItem("3", "f", "Circulation frequency ranking", frequency_screen),
            MenuItem("4", "c", "Generate statistical charts (PNG)", charts_screen),
            MenuItem("5", "x", "Remove old chart files", cleanup_charts_screen),
            MenuItem("6", "h", "Help", help_screen),
        ],
    ).run()


def summary_screen():
    print_title("SYSTEM SUMMARY")
    summary = stats_service.get_summary()
    labels = [
        ("total_books", "Total book titles"), ("total_copies", "Total book copies in stock"),
        ("total_users", "Total users"), ("current_loans", "Current loans"),
        ("current_reservations", "Current reservations"), ("overdue_loans", "Overdue loans"),
        ("low_stock_count", f"Books with stock below {LOW_STOCK_THRESHOLD}"),
    ]
    for key, label in labels:
        print(f"  {label:<34}: {summary[key]}")
    pause()
    return False


def low_stock_screen():
    print_title(f"BOOKS WITH INSUFFICIENT STOCK (< {LOW_STOCK_THRESHOLD})")
    books = stats_service.get_low_stock_books()
    print_rows([{"BookName": b.book_name, "NumStorage": b.num_storage} for b in books],
               [("BookName", "Title"), ("NumStorage", "Current stock")])
    pause()
    return False


def frequency_screen():
    print_title("CIRCULATION FREQUENCY")
    print_rows(stats_service.get_circulation_frequency(),
               [("BookId", "Book ID"), ("BookName", "Title"), ("Frequency", "Times circulated")])
    pause()
    return False


def charts_screen():
    print_title("GENERATE CHARTS")
    paths = stats_service.generate_charts()
    if not paths:
        show_result(False, "No charts were generated (no data or a chart error occurred).")
        return False
    print("Charts saved:")
    for path in paths:
        print(f"  {path}")
    pause()
    return False


def cleanup_charts_screen():
    from utils.chart_generator import chart_generator
    removed = chart_generator.cleanup_old_charts()
    show_result(True, f"Removed {removed} old chart file(s).")
    return False


def data_menu():
    Menu(
        "DATA IMPORT/EXPORT AND BACKUP",
        [
            MenuItem("1", "u", "Export user data (CSV)", export_users_screen),
            MenuItem("2", "j", "Export book data (JSON)", export_books_json_screen),
            MenuItem("3", "c", "Export book data (CSV)", export_books_csv_screen),
            MenuItem("4", "i", "Import users (JSON or CSV)", import_users_screen),
            MenuItem("5", "m", "Import books (JSON or CSV)", import_books_screen),
            MenuItem("6", "b", "Create database backup", backup_screen),
            MenuItem("7", "r", "Restore database from backup", restore_backup_screen),
            MenuItem("8", "p", "Start periodic automatic backup", periodic_backup_screen),
            MenuItem("9", "g", "View system log (last 20 lines)", view_log_screen),
            MenuItem("10", "h", "Help", help_screen),
        ],
    ).run()


def export_users_screen():
    path = data_io_service.export_users_csv()
    show_result(path is not None, f"Users exported to {path}" if path else "Export failed.")
    return False


def export_books_json_screen():
    path = data_io_service.export_books_json()
    show_result(path is not None, f"Books exported to {path}" if path else "Export failed.")
    return False


def export_books_csv_screen():
    path = data_io_service.export_books_csv()
    show_result(path is not None, f"Books exported to {path}" if path else "Export failed.")
    return False


def _ask_file_path():
    raw = ask("Path to the data file (.json or .csv)")
    return raw.strip('"').strip("'")


def import_users_screen():
    path = _ask_file_path()
    ok, msg = data_io_service.import_users(path)
    show_result(ok, msg)
    return False


def import_books_screen():
    path = _ask_file_path()
    ok, msg = data_io_service.import_books(path)
    show_result(ok, msg)
    return False


def backup_screen():
    path = backup_manager.create_backup()
    show_result(path is not None, f"Backup created: {path}" if path else "Backup failed. See the system log.")
    return False


def restore_backup_screen():
    print_title("RESTORE FROM BACKUP")
    backups = backup_manager.list_backups()
    if not backups:
        show_result(False, f"No backup files found in {FILE_PATHS['backup_dir']}.")
        return False
    for index, path in enumerate(backups, start=1):
        print(f"  [{index}] {os.path.basename(path)}")
    choice = ask("Enter the backup number")
    if not choice.isdigit() or not 1 <= int(choice) <= len(backups):
        show_result(False, "Invalid selection.")
        return False
    if not confirm("This will overwrite the current database. Continue?"):
        show_result(False, "Restore cancelled.")
        return False
    ok = backup_manager.restore_backup(backups[int(choice) - 1])
    show_result(ok, "Database restored from the backup." if ok else "Restore failed. See the system log.")
    return False


def periodic_backup_screen():
    started = backup_manager.start_periodic_backup()
    show_result(True, "Periodic automatic backup started (every 24 hours)." if started
                else "Periodic automatic backup is already running.")
    return False


def view_log_screen():
    print_title("SYSTEM LOG (last 20 entries)")
    try:
        with open(FILE_PATHS["log_file"], "r", encoding="utf-8") as handle:
            lines = handle.readlines()
        for line in lines[-20:]:
            print(line.rstrip())
        if not lines:
            print("  (log is empty)")
    except FileNotFoundError:
        print("  Log file not found yet.")
    except PermissionError:
        print("  Permission denied while reading the log file.")
    except (OSError, UnicodeDecodeError):
        print("  Could not read the log file.")
    pause()
    return False
