"""Command-line menus: main, user, administrator and their sub-menus, plus help."""
import os
from datetime import date, timedelta

from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS, LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui.console import (
    MenuOption,
    ask,
    confirm,
    pause,
    print_header,
    print_table,
    read_optional,
    read_secret,
    read_valid,
    run_menu,
)
from utils.backup import backup_database, list_backups, restore_database
from utils.database import db_manager
from utils.validators import validator

BOOK_COLUMNS = [
    "BookId", "BookName", "Auth", "Category", "Publisher",
    "PublishTime", "NumStorage", "NumCanBorrow", "NumBookinged",
]

INPUT_HELP = """
  Student ID : 4-10 letters or digits (e.g. 2024001, admin).
  Name       : 1-20 characters, Chinese or English.
  Password   : 6-32 characters. Stored as an MD5 hash.
  Contact    : optional phone number (e.g. +86 13800138000) or email address.
  Book ID    : 1-30 letters, digits or hyphens (ISBN recommended).
  Title      : 1-30 characters.   Author: 1-20 characters.
  Category   : optional, 1-10 characters.   Publisher: optional, 1-30 characters.
  Date       : YYYY-MM-DD, must be a real calendar date (e.g. 2023-09-01).
  Stock      : non-negative whole number (e.g. 5).
  Forbidden  : < > ; ' " ` and control characters.
"""

FUNCTION_HELP = """
  Regular users:
    Borrow book        - borrow an available book (limit 5 books, 30-day loan period).
    Return book        - return a book you borrowed; the reservation queue is notified.
    Reserve book       - join the queue for a book that is out of stock.
    Cancel reservation - leave the reservation queue.
    Search books       - search by title (fuzzy), author, category, book ID or publisher.
    Book status        - view a book's details, availability and queue.
    My circulation     - view current loans, reservations and past returns.
    Change password    - update your own password.

  Administrators (in addition to the above):
    User management    - list, search, add, edit, change privilege, delete users.
    Book management    - add, update, delete (with confirmation), search and list books.
    Circulation        - view active and overdue loans; lend or return books for users.
    Statistics         - overview, low-stock list, circulation frequency, PNG charts.
    Data management    - export users (CSV) and books (JSON); import JSON/CSV; backup/restore.
"""

SHORTCUT_HELP = """
  Main menu  : 1 / L login, 2 / R register, 3 / I system info, 4 / H help, 0 exit.
  User menu  : B borrow, T return, V reserve, C cancel reservation, S search,
               D book status, M my circulation, P change password, 0 logout.
  Admin menu : U users, K books, C circulation, T statistics, X data, R user functions, 0 logout.
  Everywhere : ? shows shortcut help, b cancels a prompt and goes back.
"""


def _current_student_id():
    return auth_service.current_user["StudentId"]


def _print_result(result):
    success, message = result
    lines = str(message).split("\n")
    tag = "[OK]" if success else "[FAILED]"
    print(f"  {tag} {lines[0]}")
    for line in lines[1:]:
        print(f"  {line.strip()}")


def _non_empty_secret(value):
    return (True, "") if value else (False, "Password cannot be empty.")


def _require_admin():
    if not auth_service.is_admin():
        print("  Permission denied: this function is available to administrators only.")
        return False
    return True


def _require_login():
    if not auth_service.is_logged_in():
        print("  Please log in first.")
        return False
    return True


def _due_info(borrow_time):
    due = date.fromisoformat(borrow_time) + timedelta(days=LOAN_PERIOD_DAYS)
    return due.isoformat(), date.today() > due


def _show_text(title, text):
    print_header(title)
    print(text)
    pause()


# ---------------------------------------------------------------- main menu

def main_menu():
    options = [
        MenuOption("1", "L", "User login", login_action),
        MenuOption("2", "R", "User registration", register_action),
        MenuOption("3", "I", "System information", show_system_info),
        MenuOption("4", "H", "Help information", show_help_menu),
    ]
    run_menu("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", options, back_label="Exit system")


def login_action():
    print_header("USER LOGIN")
    print("  Type b at any prompt to go back.")
    student_id = read_valid("Student ID", validator.validate_student_id)
    password = read_valid("Password", _non_empty_secret, secret=True)
    success, message = auth_service.login(student_id, password)
    print(f"  {message}")
    if not success:
        pause()
        return
    try:
        if auth_service.is_admin():
            admin_menu()
        else:
            user_menu()
    finally:
        auth_service.logout()
        print("  You have been logged out.")


def register_action():
    print_header("USER REGISTRATION")
    student_id = read_valid("Student ID (4-10 letters/digits)", validator.validate_student_id)
    name = read_valid("Name (1-20 characters)", validator.validate_name)
    while True:
        password = read_valid("Password (6-32 characters)", validator.validate_password, secret=True)
        repeat = read_secret("Repeat password")
        if password != repeat:
            print("  [Input error] Passwords do not match. Please try again.")
            continue
        break
    tel = read_optional("Contact phone/email", validator.validate_tel)
    _print_result(user_service.register_user(student_id, name, password, tel or None))


def show_system_info():
    print_header("SYSTEM INFORMATION")
    print(f"  Database mode : {db_mode_manager.current_mode or 'not selected'}")
    print(f"  Database file : {db_manager.db_path}")
    print(f"  Connection    : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"  Log file      : {os.path.join(FILE_PATHS['log_dir'], 'system.log')}")
    print(f"  Backup folder : {FILE_PATHS['backup_dir']}")
    print(f"  Chart folder  : {FILE_PATHS['chart_dir']}")
    overview = stats_service.get_overview()
    print(f"  Books / Users : {overview['total_books']} / {overview['total_users']}")
    for table in ("user", "book", "user_book"):
        columns = db_manager.execute_query(f"PRAGMA table_info({table})")
        print(f"\n  Table '{table}' ({len(columns)} columns):")
        for col in columns:
            key = "PRIMARY KEY" if col["pk"] else ""
            print(f"    {col['name']:<14}{str(col['type']):<14}{key}")
    pause()


def show_help_menu():
    options = [
        MenuOption("1", "I", "Input format instructions",
                   lambda: _show_text("INPUT FORMAT INSTRUCTIONS", INPUT_HELP)),
        MenuOption("2", "F", "Function descriptions",
                   lambda: _show_text("FUNCTION DESCRIPTIONS", FUNCTION_HELP)),
        MenuOption("3", "K", "Shortcut keys",
                   lambda: _show_text("SHORTCUT KEYS", SHORTCUT_HELP)),
    ]
    run_menu("HELP", options, back_label="Back to main menu")


# ---------------------------------------------------------------- user menu

def user_menu():
    if not _require_login():
        return
    user = auth_service.current_user
    options = [
        MenuOption("1", "B", "Borrow a book", borrow_action),
        MenuOption("2", "T", "Return a book", return_action),
        MenuOption("3", "V", "Reserve a book", reserve_action),
        MenuOption("4", "C", "Cancel a reservation", cancel_reservation_action),
        MenuOption("5", "S", "Search books", search_books_menu),
        MenuOption("6", "D", "Book status / details", book_status_action),
        MenuOption("7", "M", "My circulation history", my_history_action),
        MenuOption("8", "P", "Change password", change_password_action),
    ]
    run_menu(f"USER MENU - {user['Name']} ({user['StudentId']})", options, back_label="Logout")


def borrow_action():
    if not _require_login():
        return
    print_header("BORROW A BOOK")
    book_id = read_valid("Book ID", validator.validate_book_id)
    _print_result(borrow_service.borrow_book(_current_student_id(), book_id))


def return_action():
    if not _require_login():
        return
    print_header("RETURN A BOOK")
    book_id = read_valid("Book ID", validator.validate_book_id)
    _print_result(borrow_service.return_book(_current_student_id(), book_id))


def reserve_action():
    if not _require_login():
        return
    print_header("RESERVE A BOOK")
    book_id = read_valid("Book ID", validator.validate_book_id)
    _print_result(borrow_service.reserve_book(_current_student_id(), book_id))


def cancel_reservation_action():
    if not _require_login():
        return
    print_header("CANCEL A RESERVATION")
    book_id = read_valid("Book ID", validator.validate_book_id)
    _print_result(borrow_service.cancel_reservation(_current_student_id(), book_id))


def search_books_menu():
    print_header("SEARCH BOOKS")
    print("  [1] Title (fuzzy)   [2] Author (exact)   [3] Category (exact)")
    print("  [4] Book ID (exact) [5] Publisher (exact)")
    mapping = {
        "1": ("title", "Title keyword"),
        "2": ("author", "Author name"),
        "3": ("category", "Category"),
        "4": ("id", "Book ID"),
        "5": ("publisher", "Publisher name"),
    }
    choice = ask("Choose search type (1-5)")
    if choice not in mapping:
        print("  Invalid search type.")
        return
    criterion, label = mapping[choice]
    keyword = read_valid(label, validator.validate_search_keyword)
    results = book_service.search_books(criterion, keyword)
    print(f"  {len(results)} book(s) found.")
    print_table(results, BOOK_COLUMNS)


def _print_book_status(status, show_borrowers):
    book = status["book"]
    print_header("BOOK STATUS")
    for key in BOOK_COLUMNS:
        value = book.get(key)
        print(f"  {key:<14}: {'-' if value in (None, '') else value}")
    print(f"  {'Available now':<14}: {status['available']}")
    print(f"  {'On loan':<14}: {len(status['on_loan'])} copy(ies)")
    print(f"  {'Queue length':<14}: {len(status['queue'])}")
    if show_borrowers and status["on_loan"]:
        print("\n  Current loans:")
        print_table(status["on_loan"], ["StudentId", "Name", "BorrowTime"])
    if show_borrowers and status["queue"]:
        print("\n  Reservation queue:")
        print_table(status["queue"], ["BookingState", "StudentId", "Name"])


def book_status_action():
    print_header("BOOK STATUS")
    book_id = read_valid("Book ID", validator.validate_book_id)
    status = book_service.get_book_status(book_id)
    if status is None:
        print("  [FAILED] Book not found.")
        return
    _print_book_status(status, show_borrowers=auth_service.is_admin())


def my_history_action():
    if not _require_login():
        return
    data = borrow_service.get_user_circulation(_current_student_id())
    print_header("MY CIRCULATION HISTORY")

    print("  Currently borrowed:")
    borrowed_rows = []
    for row in data["borrowed"]:
        due, overdue = _due_info(row["BorrowTime"])
        borrowed_rows.append({
            "BookId": row["BookId"],
            "Title": row["BookName"],
            "Borrowed": row["BorrowTime"],
            "Due": due,
            "Status": "OVERDUE" if overdue else "On loan",
        })
    print_table(borrowed_rows, ["BookId", "Title", "Borrowed", "Due", "Status"])

    print("\n  Reservations:")
    reserved_rows = [
        {"BookId": r["BookId"], "Title": r["BookName"], "Queue": r["BookingState"]}
        for r in data["reserved"]
    ]
    print_table(reserved_rows, ["BookId", "Title", "Queue"])

    print("\n  Past returns:")
    history_rows = [
        {"BookId": r["BookId"], "Title": r["BookName"], "Borrowed": r["BorrowTime"], "Returned": r["ReturnTime"]}
        for r in data["history"]
    ]
    print_table(history_rows, ["BookId", "Title", "Borrowed", "Returned"])
    pause()


def change_password_action():
    if not _require_login():
        return
    print_header("CHANGE PASSWORD")
    old_password = read_valid("Current password", _non_empty_secret, secret=True)
    new_password = read_valid("New password (6-32 characters)", validator.validate_password, secret=True)
    repeat = read_secret("Repeat new password")
    if new_password != repeat:
        print("  [FAILED] The new passwords do not match.")
        return
    _print_result(auth_service.change_password(old_password, new_password))


# ---------------------------------------------------------------- admin menu

def admin_menu():
    if not _require_admin():
        return
    options = [
        MenuOption("1", "U", "User management", user_management_menu),
        MenuOption("2", "K", "Book management", book_management_menu),
        MenuOption("3", "C", "Circulation management", circulation_management_menu),
        MenuOption("4", "T", "System statistics", statistics_menu),
        MenuOption("5", "X", "Data import/export and backup", data_management_menu),
        MenuOption("6", "R", "Regular user functions", user_menu),
    ]
    run_menu("ADMINISTRATOR MENU", options, back_label="Logout")


def user_management_menu():
    if not _require_admin():
        return
    options = [
        MenuOption("1", "L", "List all users", list_users_action),
        MenuOption("2", "F", "Find user", find_user_action),
        MenuOption("3", "A", "Add user", register_action),
        MenuOption("4", "E", "Edit user information", edit_user_action),
        MenuOption("5", "P", "Change user privilege", change_privilege_action),
        MenuOption("6", "D", "Delete user", delete_user_action),
    ]
    run_menu("USER MANAGEMENT", options)


def list_users_action():
    print_header("ALL USERS")
    print_table(user_service.get_all_users(), ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"])
    pause()


def find_user_action():
    student_id = read_valid("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("  [FAILED] User not found.")
        return
    print_table([user], ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"])


def edit_user_action():
    print_header("EDIT USER")
    student_id = read_valid("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("  [FAILED] User not found.")
        return
    print("  Leave a field blank to keep its current value.")
    name = read_optional("New name", validator.validate_name, allow_clear=False, hint="Enter to keep")
    tel = read_optional("New contact", validator.validate_tel, hint="Enter to keep")
    password = read_secret("New password (blank to keep)")
    if password:
        ok, error = validator.validate_password(password)
        if not ok:
            print(f"  [Input error] {error}")
            return
    _print_result(user_service.update_user(
        student_id,
        name=name,
        tel=tel,
        password=password or None,
    ))


def change_privilege_action():
    print_header("CHANGE USER PRIVILEGE")
    student_id = read_valid("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("  [FAILED] User not found.")
        return
    if student_id == _current_student_id():
        print("  [FAILED] You cannot change your own privilege level.")
        return
    currently_admin = int(user["IsAdmin"] or 0) == 1
    action = "Revoke administrator privilege from" if currently_admin else "Grant administrator privilege to"
    if not confirm(f"{action} user '{student_id}'?"):
        print("  Operation cancelled.")
        return
    _print_result(user_service.set_user_role(student_id, not currently_admin))


def delete_user_action():
    print_header("DELETE USER")
    student_id = read_valid("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("  [FAILED] User not found.")
        return
    if student_id == _current_student_id():
        print("  [FAILED] You cannot delete the account you are logged in with.")
        return
    if not confirm(f"Permanently delete user '{user['Name']}' ({student_id})?"):
        print("  Operation cancelled.")
        return
    _print_result(user_service.delete_user(student_id))


def book_management_menu():
    if not _require_admin():
        return
    options = [
        MenuOption("1", "A", "Add book", add_book_action),
        MenuOption("2", "E", "Update book", update_book_action),
        MenuOption("3", "D", "Delete book", delete_book_action),
        MenuOption("4", "S", "Search books", search_books_menu),
        MenuOption("5", "V", "View book status", book_status_action),
        MenuOption("6", "L", "List all books", list_books_action),
    ]
    run_menu("BOOK MANAGEMENT", options)


def _unique_book_id_validator(value):
    ok, error = validator.validate_book_id(value)
    if not ok:
        return ok, error
    if book_service.get_book_by_id(value):
        return False, "This Book ID already exists. Choose another ID or use 'Update book'."
    return True, ""


def add_book_action():
    print_header("ADD BOOK")
    title = read_valid("Book title (1-30 characters)", validator.validate_book_name)
    book_id = read_valid("Book ID (letters, digits, hyphens)", _unique_book_id_validator)
    author = read_valid("Author (1-20 characters)", validator.validate_author)
    category = read_optional("Category (1-10 characters)", validator.validate_category, allow_clear=False)
    publisher = read_optional("Publisher (1-30 characters)", validator.validate_publisher, allow_clear=False)
    publish_time = read_optional("Publication date (YYYY-MM-DD)", validator.validate_date, allow_clear=False)
    stock = read_valid("Stock quantity (non-negative integer)", validator.validate_stock)
    _print_result(book_service.add_book(
        title, book_id, author,
        category or None, publisher or None, publish_time or None, int(stock),
    ))


def update_book_action():
    print_header("UPDATE BOOK")
    book_id = read_valid("Book ID", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  [FAILED] Book not found.")
        return
    print(f"  Current: '{book['BookName']}' by {book['Auth']}, stock {book['NumStorage']}")
    print("  Leave a field blank to keep its current value.")
    title = read_optional("New title", validator.validate_book_name, allow_clear=False, hint="Enter to keep")
    author = read_optional("New author", validator.validate_author, allow_clear=False, hint="Enter to keep")
    category = read_optional("New category", validator.validate_category, hint="Enter to keep")
    publisher = read_optional("New publisher", validator.validate_publisher, hint="Enter to keep")
    publish_time = read_optional("New publication date", validator.validate_date, hint="Enter to keep")
    stock_text = read_optional("New stock quantity", validator.validate_stock,
                               allow_clear=False, hint="Enter to keep")
    _print_result(book_service.update_book(
        book_id,
        book_name=title,
        auth=author,
        category=category,
        publisher=publisher,
        publish_time=publish_time,
        num_storage=stock_text,
    ))


def delete_book_action():
    print_header("DELETE BOOK")
    book_id = read_valid("Book ID", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  [FAILED] Book not found.")
        return
    if not confirm(f"Delete book '{book['BookName']}' (ID: {book_id})? This cannot be undone."):
        print("  Operation cancelled.")
        return
    _print_result(book_service.delete_book(book_id))


def list_books_action():
    print_header("ALL BOOKS")
    print_table(book_service.list_books(), BOOK_COLUMNS)
    pause()


def circulation_management_menu():
    if not _require_admin():
        return
    options = [
        MenuOption("1", "L", "View active loans", list_loans_action),
        MenuOption("2", "O", "View overdue loans", overdue_loans_action),
        MenuOption("3", "I", "Lend book to a user", lend_book_action),
        MenuOption("4", "R", "Return book for a user", return_for_user_action),
    ]
    run_menu("CIRCULATION MANAGEMENT", options)


def list_loans_action():
    print_header("ACTIVE LOANS")
    print_table(stats_service.get_active_loans(),
                ["StudentId", "Name", "BookId", "BookName", "BorrowTime"])
    pause()


def overdue_loans_action():
    print_header("OVERDUE LOANS")
    print_table(stats_service.get_overdue_loans(),
                ["StudentId", "Name", "BookId", "BookName", "BorrowTime", "DueDate", "DaysOverdue"])
    pause()


def lend_book_action():
    print_header("LEND BOOK TO A USER")
    student_id = read_valid("Student ID", validator.validate_student_id)
    book_id = read_valid("Book ID", validator.validate_book_id)
    _print_result(borrow_service.borrow_book(student_id, book_id))


def return_for_user_action():
    print_header("RETURN BOOK FOR A USER")
    student_id = read_valid("Student ID", validator.validate_student_id)
    book_id = read_valid("Book ID", validator.validate_book_id)
    _print_result(borrow_service.return_book(student_id, book_id))


def statistics_menu():
    if not _require_admin():
        return
    options = [
        MenuOption("1", "O", "System overview", overview_action),
        MenuOption("2", "L", "Low-stock books", low_stock_action),
        MenuOption("3", "F", "Circulation frequency", frequency_action),
        MenuOption("4", "G", "Generate statistical charts", charts_action),
    ]
    run_menu("SYSTEM STATISTICS", options)


def overview_action():
    stats = stats_service.get_overview()
    print_header("SYSTEM OVERVIEW")
    print(f"  Total books          : {stats['total_books']}")
    print(f"  Total users          : {stats['total_users']}")
    print(f"  Total stock copies   : {stats['total_copies']}")
    print(f"  Current loans        : {stats['active_loans']}")
    print(f"  Current reservations : {stats['active_reservations']}")
    pause()


def low_stock_action():
    print_header(f"BOOKS WITH STOCK BELOW {LOW_STOCK_THRESHOLD}")
    print_table(stats_service.get_low_stock_books(), ["BookId", "BookName", "NumStorage"])
    pause()


def frequency_action():
    print_header("CIRCULATION FREQUENCY")
    print_table(stats_service.get_circulation_frequency(), ["BookId", "BookName", "Frequency"])
    pause()


def charts_action():
    try:
        from utils.chart_generator import chart_generator
    except ImportError as exc:
        print(f"  [FAILED] Charts require matplotlib: {exc}")
        return
    removed = chart_generator.clean_old_charts()
    paths = stats_service.generate_charts()
    if paths:
        print(f"  [OK] {len(paths)} chart(s) saved:")
        for path in paths:
            print(f"    {path}")
    else:
        print("  [FAILED] No charts were generated (no data or a rendering error).")
    if removed:
        print(f"  Removed {removed} outdated chart file(s).")
    pause()


def data_management_menu():
    if not _require_admin():
        return
    options = [
        MenuOption("1", "E", "Export users (CSV)", export_users_action),
        MenuOption("2", "J", "Export books (JSON)", export_books_action),
        MenuOption("3", "I", "Import users (JSON/CSV)", import_users_action),
        MenuOption("4", "M", "Import books (JSON/CSV)", import_books_action),
        MenuOption("5", "B", "Backup database now", backup_action),
        MenuOption("6", "L", "List backups", list_backups_action),
        MenuOption("7", "R", "Restore from backup", restore_action),
    ]
    run_menu("DATA IMPORT / EXPORT / BACKUP", options)


def export_users_action():
    _print_result(data_io_service.export_users_csv())


def export_books_action():
    _print_result(data_io_service.export_books_json())


def _ask_file_path(label):
    path = ask(label)
    if not path:
        print("  [Input error] A file path is required.")
        return None
    return os.path.abspath(path)


def import_users_action():
    path = _ask_file_path("Path to users file (.json or .csv)")
    if path:
        _print_result(data_io_service.import_users(path))


def import_books_action():
    path = _ask_file_path("Path to books file (.json or .csv)")
    if path:
        _print_result(data_io_service.import_books(path))


def backup_action():
    target = backup_database(reason="manual")
    if target:
        print(f"  [OK] Backup saved to {target}")
    else:
        print("  [FAILED] Backup could not be created. See logs/system.log.")


def list_backups_action():
    backups = list_backups()
    print_header("AVAILABLE BACKUPS")
    if not backups:
        print("  No backup files found.")
    for path in backups:
        print(f"  {path}")
    pause()


def restore_action():
    backups = list_backups()
    if backups:
        print("  Available backups:")
        for index, path in enumerate(backups, start=1):
            print(f"    [{index}] {os.path.basename(path)}")
    choice = ask("Enter a backup number or a full file path")
    if choice.isdigit() and backups and 1 <= int(choice) <= len(backups):
        path = backups[int(choice) - 1]
    elif choice:
        path = os.path.abspath(choice)
    else:
        print("  [Input error] A backup selection is required.")
        return
    if not confirm("Restoring replaces the current database (a safety backup is made first). Continue?"):
        print("  Operation cancelled.")
        return
    if restore_database(path):
        print("  [OK] Database restored successfully.")
    else:
        print("  [FAILED] Restore failed. The current data was not modified; see logs/system.log.")
