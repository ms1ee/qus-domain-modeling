"""Multi-level command-line menus: main -> user / administrator -> functional submenus."""
import os

from config.database_mode import db_mode_manager
from config.settings import LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_service import data_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui.console import (
    CancelInput,
    ask,
    ask_secret,
    ask_valid,
    confirm,
    pause,
    print_header,
    print_table,
    raw_choice,
)
from utils.database import db_manager, describe_schema
from utils.validators import validator

BOOK_COLUMNS = ["BookId", "BookName", "Auth", "Category", "Publisher", "PublishTime",
                "NumStorage", "NumCanBorrow", "NumBookinged"]

HELP_INPUT = """
INPUT FORMAT INSTRUCTIONS
  Student ID : 1-20 letters or digits, no special characters.
  Password   : 6-40 characters (stored as an MD5 hash).
  Name       : 1-20 characters (letters, digits, spaces, . ' -).
  Contact    : optional phone number or email address (up to 30 characters).
  Book ID    : 1-30 characters (letters, digits, - _ .), ISBN recommended.
  Title      : 1-30 characters.  Author: 1-20 characters.
  Category   : optional, up to 10 characters.  Publisher: optional, up to 30 characters.
  Dates      : YYYY-MM-DD (the date must exist, e.g. 2024-02-29).
  Stock      : non-negative whole number.
"""

HELP_FUNCTIONS = """
FUNCTION DESCRIPTIONS
  Regular users : borrow (max 5 books, max 2 copies of one title), return,
                  reserve out-of-stock books (queue), search books, view own
                  circulation history, query book status.
  Administrators: user management (CRUD, roles), book management (add, modify,
                  delete, search), circulation management on behalf of students,
                  system statistics and charts, data import/export, backup/restore.
  Loan period   : 30 days. Returned copies are allocated automatically to the
                  next reservation in the queue.
"""

HELP_SHORTCUTS = """
SHORTCUT KEYS
  Numbers select menu items; letters in [brackets] are shortcuts.
  0 or b : go back to the previous menu (or exit from the main menu).
  h      : show this help from any menu.
  Enter a cancel word (b, back, cancel) at any prompt to abandon the action.
"""


# ---------------------------------------------------------------- helpers

def run_menu(title, options, back_label="Back"):
    """Show a menu until the user goes back. options: list of (shortcut, label, handler).
    A handler returning 'exit' terminates the whole program; other results are ignored."""
    while True:
        print_header(title)
        for number, (shortcut, label, _handler) in enumerate(options, start=1):
            print(f"  {number}. {label}  [{shortcut}]")
        print(f"  0. {back_label}  [b]")
        print("  h. Help")
        choice = raw_choice("Select an option: ").lower()
        if choice in ("0", "b"):
            return "back"
        if choice == "h":
            help_menu()
            continue
        handler = None
        for number, (shortcut, _label, func) in enumerate(options, start=1):
            if choice in (str(number), shortcut):
                handler = func
                break
        if handler is None:
            print("Invalid option. Please try again.")
            continue
        try:
            result = handler()
        except CancelInput:
            print("Operation cancelled.")
            result = None
        if result == "exit":
            return "exit"


def _show(result):
    _ok, message = result
    print(message)
    pause()


def _print_book_details(book):
    fields = [("Title", "BookName"), ("Book ID", "BookId"), ("Author", "Auth"),
              ("Category", "Category"), ("Publisher", "Publisher"),
              ("Publication date", "PublishTime"), ("Stock", "NumStorage"),
              ("Available", "NumCanBorrow"), ("Reserved", "NumBookinged")]
    for label, key in fields:
        value = book.get(key)
        print(f"  {label:<18}: {'-' if value in (None, '') else value}")


def _print_user_details(user):
    role = "Administrator" if user.get("IsAdmin") == 1 else "Regular user"
    print(f"  {'Student ID':<14}: {user['StudentId']}")
    print(f"  {'Name':<14}: {user['Name']}")
    print(f"  {'Role':<14}: {role}")
    print(f"  {'Contact':<14}: {user.get('tel') or '-'}")
    print(f"  {'Created':<14}: {user.get('CreateTime')}")


def _print_books(rows):
    print_table(rows, BOOK_COLUMNS)
    print(f"  {len(rows)} record(s) found.")


def _current_student_id():
    user = auth_service.current_user
    return user["StudentId"] if user else ""


def _yes_no(prompt):
    return ask(f"{prompt} (y/n): ").lower() in ("y", "yes")


def _new_password():
    while True:
        password = ask_secret("Password (6-40 characters): ")
        valid, message = validator.validate_password(password)
        if not valid:
            print(f"  Invalid input: {message}")
            continue
        if ask_secret("Confirm password: ") != password:
            print("  Passwords do not match. Please try again.")
            continue
        return password


# ---------------------------------------------------------------- help

def help_menu():
    while True:
        print_header("HELP INFORMATION")
        print("  1. Input format instructions")
        print("  2. Function descriptions")
        print("  3. Shortcut keys")
        print("  0. Back")
        choice = raw_choice("Select an option: ")
        if choice in ("0", "b"):
            return
        texts = {"1": HELP_INPUT, "2": HELP_FUNCTIONS, "3": HELP_SHORTCUTS}
        if choice in texts:
            print(texts[choice])
            pause()
        else:
            print("Invalid option.")


# ---------------------------------------------------------------- main menu

def system_info():
    print_header("SYSTEM INFORMATION")
    print(f"  Database mode  : {db_mode_manager.current_mode}")
    print(f"  Database file  : {db_manager.db_path}")
    status = "Connected" if db_manager.test_connection() else "NOT connected"
    print(f"  Connection     : {status}")
    for table, columns in describe_schema().items():
        print(f"\n  Table '{table}' ({len(columns)} columns):")
        print_table(columns, ["name", "type", "notnull", "pk"])
    overview = stats_service.get_overview()
    print(f"\n  Books: {overview['total_books']}  Users: {overview['total_users']}  "
          f"Active loans: {overview['active_loans']}  Reservations: {overview['active_reservations']}")
    pause()


def register_flow():
    print_header("USER REGISTRATION")
    student_id = ask_valid("Student ID (1-20 letters/digits)", validator.validate_student_id)
    name = ask_valid("Name (1-20 characters)", validator.validate_name)
    password = _new_password()
    tel = ask_valid("Contact - phone or email", validator.validate_tel, optional=True)
    _show(user_service.register_user(student_id, name, password, tel or None))


def login_flow():
    print_header("USER LOGIN")
    student_id = ask_valid("Student ID", validator.validate_student_id)
    password = ask_secret("Password: ")
    ok, message = auth_service.login(student_id, password)
    print(message)
    if not ok:
        pause()
        return None
    try:
        if auth_service.is_admin():
            admin_menu()
        else:
            user_menu(back_label="Logout")
    finally:
        auth_service.logout()
    return None


def exit_action():
    return "exit"


def main_menu():
    options = [
        ("l", "User login", login_flow),
        ("r", "User registration", register_flow),
        ("i", "System information", system_info),
        ("x", "Exit system", exit_action),
    ]
    return run_menu("MAIN MENU - Library Management System", options, back_label="Exit system")


# ---------------------------------------------------------------- regular user functions

def user_menu(back_label="Back"):
    options = [
        ("o", "Borrow a book", borrow_action),
        ("r", "Return a book", return_action),
        ("v", "Reserve an out-of-stock book", reserve_action),
        ("s", "Search books", search_menu),
        ("m", "My circulation history", my_circulation_action),
        ("t", "Book status query", book_status_action),
    ]
    return run_menu("USER MENU", options, back_label=back_label)


def borrow_action():
    book_id = ask_valid("Book ID", validator.validate_book_id)
    _show(borrow_service.borrow_book(_current_student_id(), book_id))


def return_action():
    book_id = ask_valid("Book ID", validator.validate_book_id)
    _show(borrow_service.return_book(_current_student_id(), book_id))


def reserve_action():
    book_id = ask_valid("Book ID", validator.validate_book_id)
    _show(borrow_service.reserve_book(_current_student_id(), book_id))


def _print_circulation(student_id):
    data = borrow_service.get_user_circulation(student_id)
    print("\n-- Currently borrowed --")
    print_table(data["borrowed"], ["BookId", "BookName", "BorrowTime", "DueDate", "Overdue"])
    print("\n-- Reservations --")
    print_table(data["reserved"], ["BookId", "BookName", "BorrowTime", "BookingState"])
    print("\n-- Returned history --")
    print_table(data["history"], ["BookId", "BookName", "BorrowTime", "ReturnTime"])


def my_circulation_action():
    _print_circulation(_current_student_id())
    pause()


def _print_book_status(book_id):
    info = borrow_service.get_book_circulation(book_id)
    if info is None:
        print("Book not found.")
        return
    _print_book_details(info["book"])
    print("\n-- Active loans --")
    print_table(info["loans"], ["StudentId", "BorrowTime"])
    print("\n-- Reservation queue --")
    print_table(info["reservations"], ["BookingState", "StudentId", "BorrowTime"])


def book_status_action():
    book_id = ask_valid("Book ID", validator.validate_book_id)
    _print_book_status(book_id)
    pause()


def search_menu():
    options = [
        ("t", "Search by title (fuzzy)", lambda: _search("Title keyword", book_service.search_by_title)),
        ("a", "Search by author (exact)", lambda: _search("Author name", book_service.search_by_author)),
        ("c", "Filter by category", lambda: _search("Category", book_service.search_by_category)),
        ("i", "Search by book ID (exact)", _search_by_id_action),
        ("p", "Search by publisher (exact)", lambda: _search("Publisher name", book_service.search_by_publisher)),
        ("l", "List all books", _list_books_action),
    ]
    return run_menu("BOOK SEARCH", options)


def _search(label, fetch):
    keyword = ask(f"{label}: ")
    if not keyword:
        print("Input cannot be empty.")
    else:
        _print_books(fetch(keyword))
    pause()


def _search_by_id_action():
    book_id = ask_valid("Book ID", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    _print_books([book] if book else [])
    pause()


def _list_books_action():
    _print_books(book_service.get_all_books())
    pause()


# ---------------------------------------------------------------- administrator

def admin_menu():
    options = [
        ("u", "User management", user_management_menu),
        ("k", "Book management", book_management_menu),
        ("c", "Circulation management", circulation_menu),
        ("s", "System statistics", statistics_menu),
        ("d", "Data import/export and backup", data_menu),
        ("p", "Regular user functions", lambda: user_menu(back_label="Back")),
    ]
    return run_menu("ADMINISTRATOR MENU", options, back_label="Logout")


def user_management_menu():
    options = [
        ("l", "List all users", list_users_action),
        ("v", "View user details", view_user_action),
        ("a", "Add user", add_user_action),
        ("e", "Update user information", update_user_action),
        ("g", "Change user privilege level", change_role_action),
        ("d", "Delete user", delete_user_action),
    ]
    return run_menu("USER MANAGEMENT", options)


def list_users_action():
    print_table(user_service.get_all_users(), ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"])
    pause()


def view_user_action():
    student_id = ask_valid("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("User not found.")
    else:
        _print_user_details(user)
    pause()


def add_user_action():
    student_id = ask_valid("Student ID", validator.validate_student_id)
    name = ask_valid("Name", validator.validate_name)
    password = _new_password()
    tel = ask_valid("Contact (optional)", validator.validate_tel, optional=True)
    is_admin = _yes_no("Grant administrator privileges?")
    _show(user_service.create_user(student_id, name, password, tel or None, is_admin))


def update_user_action():
    student_id = ask_valid("Student ID to update", validator.validate_student_id)
    if user_service.get_user_by_id(student_id) is None:
        print("User not found.")
        pause()
        return
    print("Leave a field empty to keep its current value.")
    name = ask_valid("New name", validator.validate_name, optional=True)
    password = ask_secret("New password (Enter to keep): ")
    tel = ask_valid("New contact", validator.validate_tel, optional=True)
    if not confirm("Apply these changes?"):
        print("Update cancelled.")
        pause()
        return
    _show(user_service.update_user(student_id, name=name or None,
                                   password=password or None, tel=tel or None))


def change_role_action():
    student_id = ask_valid("Student ID", validator.validate_student_id)
    is_admin = _yes_no("Grant administrator privileges? (n = regular user)")
    _show(user_service.set_user_role(student_id, is_admin))


def delete_user_action():
    student_id = ask_valid("Student ID to delete", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("User not found.")
        pause()
        return
    if not confirm(f"Delete user '{student_id}' ({user['Name']})?"):
        print("Deletion cancelled.")
        pause()
        return
    _show(user_service.delete_user(student_id))


def book_management_menu():
    options = [
        ("a", "Add a book", add_book_action),
        ("m", "Modify book information", modify_book_action),
        ("d", "Delete a book", delete_book_action),
        ("s", "Search books", search_menu),
    ]
    return run_menu("BOOK MANAGEMENT", options)


def add_book_action():
    title = ask_valid("Book title (1-30 characters)", validator.validate_book_name)
    book_id = ask_valid("Book ID (ISBN recommended)", validator.validate_book_id)
    author = ask_valid("Author (1-20 characters)", validator.validate_author)
    category = ask_valid("Category", validator.validate_category, optional=True)
    publisher = ask_valid("Publisher", validator.validate_publisher, optional=True)
    publish_time = ask_valid("Publication date (YYYY-MM-DD)", validator.validate_optional_date, optional=True)
    stock = ask_valid("Stock quantity", validator.validate_non_negative_int)
    _show(book_service.add_book(title, book_id, author, category or None, publisher or None,
                                publish_time or None, int(stock)))


def modify_book_action():
    book_id = ask_valid("Book ID to modify", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("Book not found.")
        pause()
        return
    _print_book_details(book)
    print("Leave a field empty to keep its current value.")
    title = ask_valid("New title", validator.validate_book_name, optional=True)
    author = ask_valid("New author", validator.validate_author, optional=True)
    category = ask_valid("New category", validator.validate_category, optional=True)
    publisher = ask_valid("New publisher", validator.validate_publisher, optional=True)
    publish_time = ask_valid("New publication date", validator.validate_optional_date, optional=True)
    stock = ask_valid("New stock quantity", validator.validate_non_negative_int, optional=True)
    _show(book_service.update_book(
        book_id,
        book_name=title or None,
        auth=author or None,
        category=category or None,
        publisher=publisher or None,
        publish_time=publish_time or None,
        num_storage=int(stock) if stock else None,
    ))


def delete_book_action():
    book_id = ask_valid("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("Book not found.")
        pause()
        return
    if not confirm(f"Delete '{book['BookName']}' (ID: {book_id})?"):
        print("Deletion cancelled.")
        pause()
        return
    _show(book_service.delete_book(book_id))


def circulation_menu():
    options = [
        ("o", "Borrow on behalf of a student", lambda: _admin_circulation("borrow")),
        ("r", "Return on behalf of a student", lambda: _admin_circulation("return")),
        ("v", "Reserve on behalf of a student", lambda: _admin_circulation("reserve")),
        ("s", "View a student's circulation", student_circulation_action),
        ("t", "View a book's circulation status", book_status_admin_action),
    ]
    return run_menu("CIRCULATION MANAGEMENT", options)


def _admin_circulation(operation):
    student_id = ask_valid("Student ID", validator.validate_student_id)
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if operation == "borrow":
        _show(borrow_service.borrow_book(student_id, book_id))
    elif operation == "return":
        _show(borrow_service.return_book(student_id, book_id))
    else:
        _show(borrow_service.reserve_book(student_id, book_id))


def student_circulation_action():
    student_id = ask_valid("Student ID", validator.validate_student_id)
    _print_circulation(student_id)
    pause()


def book_status_admin_action():
    book_id = ask_valid("Book ID", validator.validate_book_id)
    _print_book_status(book_id)
    pause()


def statistics_menu():
    options = [
        ("o", "Overview (books, users, loans, reservations)", overview_action),
        ("l", "Books with insufficient stock", low_stock_action),
        ("f", "Circulation frequency ranking", frequency_action),
        ("c", "Generate statistical charts (PNG)", charts_action),
    ]
    return run_menu("SYSTEM STATISTICS", options)


def overview_action():
    overview = stats_service.get_overview()
    print(f"  Total books          : {overview['total_books']}")
    print(f"  Total copies         : {overview['total_copies']}")
    print(f"  Total users          : {overview['total_users']}")
    print(f"  Current loans        : {overview['active_loans']}")
    print(f"  Current reservations : {overview['active_reservations']}")
    pause()


def low_stock_action():
    print(f"Books with stock quantity less than {LOW_STOCK_THRESHOLD}:")
    print_table(stats_service.get_low_stock_books(), ["BookName", "BookId", "NumStorage", "NumCanBorrow"])
    pause()


def frequency_action():
    print_table(stats_service.get_circulation_frequency(), ["BookId", "BookName", "Frequency"])
    pause()


def charts_action():
    paths = stats_service.generate_charts()
    if paths:
        for path in paths:
            print(f"  Chart saved: {path}")
    else:
        print("No charts were generated (no data or a rendering error occurred).")
    pause()


def data_menu():
    options = [
        ("u", "Export users to CSV", _export_action(data_service.export_users_csv)),
        ("j", "Export users to JSON", _export_action(data_service.export_users_json)),
        ("k", "Export books to JSON", _export_action(data_service.export_books_json)),
        ("v", "Export books to CSV", _export_action(data_service.export_books_csv)),
        ("i", "Import users (JSON/CSV)", _import_action(data_service.import_users)),
        ("m", "Import books (JSON/CSV)", _import_action(data_service.import_books)),
        ("p", "Create database backup now", backup_now_action),
        ("r", "Restore database from backup", restore_action),
    ]
    return run_menu("DATA IMPORT / EXPORT / BACKUP", options)


def _export_action(exporter):
    def action():
        path = ask("Output file path (Enter for default location): ") or None
        result = exporter(path)
        print(f"Export saved to: {result}" if result else "Export failed. See logs/system.log for details.")
        pause()
    return action


def _import_action(importer):
    def action():
        path = ask("Input file path (.json or .csv): ")
        _show(importer(path))
    return action


def backup_now_action():
    path = backup_service.create_backup()
    print(f"Backup created: {path}" if path else "Backup failed. See logs for details.")
    pause()


def restore_action():
    backups = backup_service.list_backups()
    if not backups:
        print("No backup files found in data/backup.")
        pause()
        return
    for number, path in enumerate(backups, start=1):
        print(f"  {number}. {os.path.basename(path)}")
    choice = ask("Select backup number: ")
    if not choice.isdigit() or not 1 <= int(choice) <= len(backups):
        print("Invalid selection.")
        pause()
        return
    if not confirm("Restoring replaces the current database."):
        print("Restore cancelled.")
        pause()
        return
    ok = backup_service.restore_backup(backups[int(choice) - 1])
    print("Restore successful." if ok else "Restore failed. See logs for details.")
    pause()
