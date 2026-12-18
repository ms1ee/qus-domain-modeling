"""Multi-level command-line menus for the Library Management System."""
import os
from dataclasses import asdict

from cli.console import (
    BACK,
    HELP,
    CancelInput,
    MenuItem,
    QuitApplication,
    ask,
    ask_secret,
    confirm,
    pause,
    print_error,
    print_success,
    print_table,
    read_line,
    show_menu,
)
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS, ensure_directories
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.statistics_service import statistics_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager, init_database
from utils.logger import log_error
from utils.validators import validator

HELP_TEXT = """
=== Input format instructions ===
  Student ID : 1-20 letters or digits (no spaces or symbols).
  Password   : 6-40 characters (stored only as an MD5 hash).
  Name       : 1-20 characters (letters, Chinese characters, spaces, . ' -).
  Contact    : optional phone number or e-mail address (max 30 characters).
  Book ID    : 1-30 characters (letters, digits, - _ .), ISBN recommended.
  Book title : 1-30 characters.  Author: 1-20.  Category: 1-10.  Publisher: 1-30.
  Dates      : YYYY-MM-DD (e.g. 2024-05-01), must be a real calendar date.
  Quantities : non-negative whole numbers.

=== Function descriptions ===
  Regular users : borrow (max 5 books, at most 2 copies of one title), return,
                  reserve an out-of-stock book into a queue, cancel a reservation,
                  view circulation history, search books and view book status.
  Administrators: user management, book management (add/update/delete/search),
                  circulation management (incl. overdue list), statistics and
                  charts, data import/export (JSON/CSV), backup and recovery.
                  Administrators also have every regular-user function.

=== Shortcut keys ===
  Enter a menu number or the shortcut letter shown in brackets.
  b    : back to the previous menu       h : show this help
  q    : quit the program                /b : cancel the current input
  Ctrl+C : interrupt the program safely
"""

BOOK_COLUMNS = [("Book ID", "book_id"), ("Title", "book_name"), ("Author", "auth"),
                ("Category", "category"), ("Publisher", "publisher"),
                ("Published", "publish_time"), ("Stock", "num_storage"),
                ("Available", "num_can_borrow"), ("Queue", "num_booked")]
LOAN_COLUMNS = [("Student ID", "StudentId"), ("Name", "Name"), ("Book ID", "BookId"),
                ("Title", "BookName"), ("Borrowed", "BorrowTime"),
                ("Due", "due_date"), ("Status", "status")]
HISTORY_COLUMNS = [("Book ID", "BookId"), ("Title", "BookName"), ("Borrowed", "BorrowTime"),
                   ("Due", "due_date"), ("Returned", "ReturnTime"), ("Status", "status")]
RESERVATION_COLUMNS = [("Student ID", "StudentId"), ("Name", "Name"), ("Book ID", "BookId"),
                       ("Title", "BookName"), ("Reserved", "BorrowTime"), ("Status", "status")]
USER_COLUMNS = [("Student ID", "student_id"), ("Name", "name"), ("Role", "role"),
                ("Contact", "tel"), ("Created", "created")]

SEARCH_FIELDS = {
    "1": ("title", "Title keyword (fuzzy match)"),
    "2": ("author", "Author (exact match)"),
    "3": ("category", "Category (exact match)"),
    "4": ("book_id", "Book ID (exact match)"),
    "5": ("publisher", "Publisher (exact match)"),
}

USER_ITEMS = [
    MenuItem("1", "o", "Borrow book"),
    MenuItem("2", "t", "Return book"),
    MenuItem("3", "v", "Reserve out-of-stock book"),
    MenuItem("4", "c", "Cancel reservation"),
    MenuItem("5", "m", "My circulation history"),
    MenuItem("6", "s", "Search books"),
    MenuItem("7", "a", "Book status"),
]
ADMIN_ITEMS = [
    MenuItem("1", "u", "User management"),
    MenuItem("2", "k", "Book management"),
    MenuItem("3", "y", "Circulation management"),
    MenuItem("4", "g", "System statistics"),
    MenuItem("5", "e", "Data import / export"),
    MenuItem("6", "p", "Backup and recovery"),
    MenuItem("7", "f", "Regular user functions"),
]
USER_MGMT_ITEMS = [
    MenuItem("1", "l", "List all users"),
    MenuItem("2", "n", "Register new user"),
    MenuItem("3", "u", "Update user information"),
    MenuItem("4", "d", "Delete user"),
    MenuItem("5", "p", "Change user permission"),
]
BOOK_MGMT_ITEMS = [
    MenuItem("1", "n", "Add book"),
    MenuItem("2", "l", "List all books"),
    MenuItem("3", "s", "Search books"),
    MenuItem("4", "u", "Update book"),
    MenuItem("5", "d", "Delete book"),
    MenuItem("6", "t", "Book status"),
]
CIRC_ITEMS = [
    MenuItem("1", "o", "Borrow on behalf of a reader"),
    MenuItem("2", "r", "Return book"),
    MenuItem("3", "v", "Reserve book"),
    MenuItem("4", "c", "Cancel reservation"),
    MenuItem("5", "a", "Active loans list"),
    MenuItem("6", "x", "Overdue loans list"),
]
STATS_ITEMS = [
    MenuItem("1", "s", "System summary"),
    MenuItem("2", "l", "Low stock books"),
    MenuItem("3", "f", "Circulation frequency"),
    MenuItem("4", "c", "Category distribution"),
    MenuItem("5", "g", "Generate charts (PNG)"),
]
DATA_ITEMS = [
    MenuItem("1", "e", "Export users (CSV/JSON)"),
    MenuItem("2", "o", "Export books (JSON/CSV)"),
    MenuItem("3", "i", "Import users (JSON/CSV)"),
    MenuItem("4", "m", "Import books (JSON/CSV)"),
]
BACKUP_ITEMS = [
    MenuItem("1", "n", "Backup now"),
    MenuItem("2", "l", "List backups"),
    MenuItem("3", "r", "Restore from backup"),
]


# ----- helpers -------------------------------------------------------------
def _report(ok, message):
    if ok:
        print_success(message)
    else:
        print_error(message)


def _safe(action):
    """Run a menu action, keeping the program alive on unexpected errors."""
    try:
        action()
    except CancelInput:
        print("Operation cancelled.")
    except QuitApplication:
        raise
    except (KeyboardInterrupt, EOFError):
        raise
    except Exception as exc:  # keep the program running
        log_error("menu_action", f"{type(exc).__name__}: {exc}")
        print_error("An unexpected error occurred. The operation was aborted; details were logged.")


def _run_menu(title, items, actions, allow_back=True, admin_only=False):
    while True:
        choice = show_menu(title, items, allow_back=allow_back)
        if choice == BACK:
            return
        if choice == HELP:
            show_help()
            continue
        action = actions.get(choice)
        if action is None:
            continue
        if admin_only and not auth_service.is_admin():
            print_error("Permission denied: administrator access is required.")
            return
        _safe(action)


def _print_books(books):
    print_table([asdict(book) for book in books], BOOK_COLUMNS)


def _target_student(label="Student ID"):
    """Administrators may act for any student; regular users only for themselves."""
    user = auth_service.current_user
    if user.is_administrator:
        return ask(f"{label} (/b to cancel)", validator.validate_student_id)
    print(f"Using your student ID: {user.student_id}")
    return user.student_id


def show_help():
    print(HELP_TEXT)
    pause()


# ----- main menu, login, registration --------------------------------------
def _exit_system():
    raise QuitApplication()


def _login():
    try:
        student_id = ask("Student ID (/b to cancel)", validator.validate_student_id)
        password = ask_secret("Password", validator.validate_password)
    except CancelInput:
        return
    ok, message = auth_service.login(student_id, password)
    if not ok:
        print_error(message)
        return
    print_success(message)
    try:
        if auth_service.current_user.is_administrator:
            admin_menu()
        else:
            user_menu()
    finally:
        auth_service.logout()


def _register():
    try:
        student_id = ask("Student ID", validator.validate_student_id)
        name = ask("Name", validator.validate_name)
        password = ask_secret("Password (6-40 characters)", validator.validate_password)
        confirm_password = ask_secret("Confirm password")
        if password != confirm_password:
            print_error("The passwords do not match.")
            return
        tel = ask("Contact phone/e-mail (optional, Enter to skip)",
                  validator.validate_tel, optional=True)
    except CancelInput:
        return
    _report(*user_service.register_user(student_id, name, password, tel or None))


def show_system_info():
    print("\n--- System information ---")
    print(f"  Database mode : {db_mode_manager.mode}")
    print(f"  Database file : {db_manager.db_path}")
    print(f"  Connection    : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"  Log directory : {FILE_PATHS['log_dir']}")
    print(f"  Backup dir    : {FILE_PATHS['backup_dir']}")
    print(f"  Chart dir     : {FILE_PATHS['chart_dir']}")
    summary = statistics_service.get_summary()
    if summary:
        print("\n--- Current figures ---")
        for label, value in summary.items():
            print(f"  {label:<22}: {value}")
    pause()


def main_menu():
    items = [
        MenuItem("1", "l", "User login"),
        MenuItem("2", "r", "User registration"),
        MenuItem("3", "i", "System information"),
        MenuItem("4", "p", "Help information"),
        MenuItem("5", "x", "Exit system"),
    ]
    actions = {"1": _login, "2": _register, "3": show_system_info,
               "4": show_help, "5": _exit_system}
    _run_menu("Library Management System - Main Menu", items, actions, allow_back=False)


# ----- regular user functions ----------------------------------------------
def _borrow_flow():
    try:
        student_id = _target_student("Borrower student ID")
        book_id = ask("Book ID (/b to cancel)", validator.validate_book_id)
    except CancelInput:
        return
    _report(*borrow_service.borrow_book(student_id, book_id))


def _return_flow():
    try:
        student_id = _target_student("Returning student ID")
        book_id = ask("Book ID (/b to cancel)", validator.validate_book_id)
    except CancelInput:
        return
    _report(*borrow_service.return_book(student_id, book_id))


def _reserve_flow():
    try:
        student_id = _target_student("Reader student ID")
        book_id = ask("Book ID (/b to cancel)", validator.validate_book_id)
    except CancelInput:
        return
    _report(*borrow_service.reserve_book(student_id, book_id))


def _cancel_reservation_flow():
    try:
        student_id = _target_student("Reader student ID")
        book_id = ask("Book ID (/b to cancel)", validator.validate_book_id)
    except CancelInput:
        return
    _report(*borrow_service.cancel_reservation(student_id, book_id))


def _history_flow():
    try:
        student_id = _target_student()
    except CancelInput:
        return
    history = borrow_service.get_user_history(student_id)
    print("\n--- Currently borrowed ---")
    print_table(history["current"], HISTORY_COLUMNS)
    print("\n--- Reservations ---")
    print_table(history["reservations"], RESERVATION_COLUMNS)
    print("\n--- Past records (returned) ---")
    print_table(history["past"], HISTORY_COLUMNS)
    pause()


def _search_books_interactive():
    """Ask for one or more search conditions (combined with AND). Returns a list or None."""
    print("\nSearch conditions (combine several with commas, e.g. 1,2):")
    for key, (_, label) in SEARCH_FIELDS.items():
        print(f"  {key}. {label}")
    try:
        selection = read_line("Choose conditions (/b to cancel): ").strip()
        if selection.lower() == "/b":
            return None
        keys = [part.strip() for part in selection.split(",") if part.strip()]
        if not keys or any(key not in SEARCH_FIELDS for key in keys):
            print_error("Invalid condition selection.")
            return None
        criteria = {}
        for key in dict.fromkeys(keys):
            name, label = SEARCH_FIELDS[key]
            criteria[name] = ask(label, validator.validate_keyword)
    except CancelInput:
        return None
    return book_service.search_books(**criteria)


def _search_flow():
    books = _search_books_interactive()
    if books is None:
        return
    print(f"\n{len(books)} book(s) found.")
    _print_books(books)
    pause()


def _book_status_flow():
    try:
        book_id = ask("Book ID (/b to cancel)", validator.validate_book_id)
    except CancelInput:
        return
    status = borrow_service.get_book_status(book_id)
    if status is None:
        print_error("Book not found.")
        return
    book = status["book"]
    print("\n--- Book details ---")
    print(f"  Title        : {book.book_name}")
    print(f"  Book ID      : {book.book_id}")
    print(f"  Author       : {book.auth}")
    print(f"  Category     : {book.category or '-'}")
    print(f"  Publisher    : {book.publisher or '-'}")
    print(f"  Published    : {book.publish_time or '-'}")
    print(f"  Stock        : {book.num_storage}")
    print(f"  Available    : {book.num_can_borrow}")
    print(f"  Reservations : {book.num_booked}")
    print(f"  Total borrowings: {status['total_borrowings']}")
    print("\n--- Current loans ---")
    print_table(status["active_loans"], LOAN_COLUMNS)
    print("\n--- Reservation queue ---")
    print_table(status["reservations"], RESERVATION_COLUMNS)
    pause()


def user_menu():
    user = auth_service.current_user
    if user is None:
        print_error("You must be logged in.")
        return
    actions = {
        "1": _borrow_flow,
        "2": _return_flow,
        "3": _reserve_flow,
        "4": _cancel_reservation_flow,
        "5": _history_flow,
        "6": _search_flow,
        "7": _book_status_flow,
    }
    _run_menu(f"Regular User Menu - {user.name} ({user.student_id})", USER_ITEMS, actions)


# ----- administrator functions ---------------------------------------------
def admin_menu():
    actions = {
        "1": user_management_menu,
        "2": book_management_menu,
        "3": circulation_management_menu,
        "4": statistics_menu,
        "5": data_menu,
        "6": backup_menu,
        "7": user_menu,
    }
    user = auth_service.current_user
    _run_menu(f"Administrator Menu - {user.name}", ADMIN_ITEMS, actions, admin_only=True)


def _list_users():
    rows = [{"student_id": u.student_id, "name": u.name, "role": u.role_name,
             "tel": u.tel or "", "created": u.create_time or ""}
            for u in user_service.get_all_users()]
    print_table(rows, USER_COLUMNS)
    pause()


def _update_user():
    try:
        student_id = ask("Student ID of the user to update (/b to cancel)",
                         validator.validate_student_id)
        user = user_service.get_user_by_id(student_id)
        if user is None:
            print_error("User not found.")
            return
        print(f"Current: name={user.name} | contact={user.tel or '-'} | role={user.role_name}")
        name = ask("New name (Enter to keep)", validator.validate_name, optional=True)
        password = ask_secret("New password (Enter to keep)", validator.validate_password,
                              optional=True)
        tel = ask("New contact (Enter to keep)", validator.validate_tel, optional=True)
    except CancelInput:
        return
    changes = {}
    if name:
        changes["name"] = name
    if password:
        changes["password"] = password
    if tel:
        changes["tel"] = tel
    if not changes:
        print("No changes were entered.")
        return
    _report(*user_service.update_user(user.student_id, **changes))


def _delete_user():
    try:
        student_id = ask("Student ID of the user to delete (/b to cancel)",
                         validator.validate_student_id)
    except CancelInput:
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_error("User not found.")
        return
    if confirm(f"Delete user {user.student_id} ({user.name})? This cannot be undone"):
        _report(*user_service.delete_user(user.student_id))
    else:
        print("Deletion cancelled.")


def _change_permission():
    try:
        student_id = ask("Student ID (/b to cancel)", validator.validate_student_id)
        role = ask("New role: 1 = Administrator, 0 = Regular user",
                   lambda v: (v in ("0", "1"), "Enter 0 or 1."))
    except CancelInput:
        return
    _report(*user_service.set_permission(student_id, role == "1"))


def user_management_menu():
    actions = {"1": _list_users, "2": _register, "3": _update_user,
               "4": _delete_user, "5": _change_permission}
    _run_menu("User Management", USER_MGMT_ITEMS, actions, admin_only=True)


def _add_book():
    try:
        title = ask("Book title", validator.validate_book_name)
        book_id = ask("Book ID (ISBN recommended)", validator.validate_book_id)
        author = ask("Author", validator.validate_author)
        category = ask("Category (optional)", validator.validate_category, optional=True)
        publisher = ask("Publisher (optional)", validator.validate_publisher, optional=True)
        publish_time = ask("Publication date YYYY-MM-DD (optional)",
                           validator.validate_date, optional=True)
        stock = ask("Stock quantity (Enter for 0)", validator.validate_non_negative_int,
                    optional=True)
    except CancelInput:
        return
    _report(*book_service.add_book(
        title, book_id, author,
        category or None, publisher or None, publish_time or None,
        int(stock) if stock else 0,
    ))


def _list_books():
    _print_books(book_service.get_all_books())
    pause()


def _update_book():
    try:
        book_id = ask("Book ID to update (/b to cancel)", validator.validate_book_id)
        book = book_service.get_book_by_id(book_id)
        if book is None:
            print_error("Book not found.")
            return
        print(f"Current: '{book.book_name}' by {book.auth}, stock {book.num_storage}")
        title = ask("New title (Enter to keep)", validator.validate_book_name, optional=True)
        author = ask("New author (Enter to keep)", validator.validate_author, optional=True)
        category = ask("New category (Enter to keep)", validator.validate_category, optional=True)
        publisher = ask("New publisher (Enter to keep)", validator.validate_publisher,
                        optional=True)
        publish_time = ask("New publication date (Enter to keep)", validator.validate_date,
                           optional=True)
        stock = ask("New stock quantity (Enter to keep)", validator.validate_non_negative_int,
                    optional=True)
    except CancelInput:
        return
    changes = {}
    if title:
        changes["book_name"] = title
    if author:
        changes["auth"] = author
    if category:
        changes["category"] = category
    if publisher:
        changes["publisher"] = publisher
    if publish_time:
        changes["publish_time"] = publish_time
    if stock:
        changes["num_storage"] = int(stock)
    if not changes:
        print("No changes were entered.")
        return
    _report(*book_service.update_book(book.book_id, **changes))


def _delete_book():
    try:
        book_id = ask("Book ID to delete (/b to cancel)", validator.validate_book_id)
    except CancelInput:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error("Book not found.")
        return
    if confirm(f"Delete '{book.book_name}' (ID: {book.book_id})? This cannot be undone"):
        _report(*book_service.delete_book(book.book_id))
    else:
        print("Deletion cancelled.")


def _search_books_menu():
    _search_flow()


def book_management_menu():
    actions = {"1": _add_book, "2": _list_books, "3": _search_books_menu,
               "4": _update_book, "5": _delete_book, "6": _book_status_flow}
    _run_menu("Book Management", BOOK_MGMT_ITEMS, actions, admin_only=True)


def _active_loans():
    print_table(borrow_service.get_active_loans(), LOAN_COLUMNS)
    pause()


def _overdue_loans():
    print_table(borrow_service.get_overdue_loans(), LOAN_COLUMNS)
    pause()


def circulation_management_menu():
    actions = {"1": _borrow_flow, "2": _return_flow, "3": _reserve_flow,
               "4": _cancel_reservation_flow, "5": _active_loans, "6": _overdue_loans}
    _run_menu("Circulation Management", CIRC_ITEMS, actions, admin_only=True)


def _stats_summary():
    summary = statistics_service.get_summary()
    if summary is None:
        print_error("Statistics are unavailable due to a database error.")
        return
    print("\n--- System summary ---")
    for label, value in summary.items():
        print(f"  {label:<22}: {value}")
    pause()


def _low_stock():
    rows = statistics_service.get_low_stock_books()
    print("\n--- Books with insufficient stock (fewer than 5 copies) ---")
    print_table(rows, [("Title", "title"), ("Book ID", "book_id"), ("Stock", "stock")])
    pause()


def _frequency():
    rows = statistics_service.get_circulation_frequency()
    print("\n--- Circulation frequency (highest first) ---")
    print_table(rows, [("Title", "title"), ("Book ID", "book_id"), ("Times", "times")])
    pause()


def _category_distribution():
    rows = statistics_service.get_category_distribution()
    print("\n--- Books per category ---")
    print_table(rows, [("Category", "category"), ("Titles", "count")])
    pause()


def _generate_charts():
    paths = statistics_service.generate_charts()
    if not paths:
        print_error("No charts were generated (no data or matplotlib unavailable).")
    for path in paths:
        print_success(f"Chart saved: {path}")
    pause()


def statistics_menu():
    actions = {"1": _stats_summary, "2": _low_stock, "3": _frequency,
               "4": _category_distribution, "5": _generate_charts}
    _run_menu("System Statistics", STATS_ITEMS, actions, admin_only=True)


def _export_users():
    raw = ask("Output file path (.csv or .json, Enter for default)", optional=True)
    path = raw or os.path.join(FILE_PATHS["export_dir"], "users_export.csv")
    _report(*data_io_service.export_users(path))


def _export_books():
    raw = ask("Output file path (.json or .csv, Enter for default)", optional=True)
    path = raw or os.path.join(FILE_PATHS["export_dir"], "books_export.json")
    _report(*data_io_service.export_books(path))


def _import_users():
    path = ask("Path of the user file to import (.json or .csv)")
    _report(*data_io_service.import_users(path))


def _import_books():
    path = ask("Path of the book file to import (.json or .csv)")
    _report(*data_io_service.import_books(path))


def data_menu():
    actions = {"1": _export_users, "2": _export_books, "3": _import_users, "4": _import_books}
    _run_menu("Data Import / Export", DATA_ITEMS, actions, admin_only=True)


def _backup_now():
    path = backup_service.backup_database()
    if path:
        print_success(f"Backup saved to {path}")
    else:
        print_error("Backup failed. See logs/system.log for details.")


def _list_backups():
    backups = backup_service.list_backups()
    print("\n--- Available backups ---")
    if not backups:
        print("  (no backups found)")
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {path}")
    pause()


def _restore_backup():
    backups = backup_service.list_backups()
    if backups:
        print("\nAvailable backups:")
        for index, path in enumerate(backups, start=1):
            print(f"  {index}. {path}")
    try:
        raw = ask("Backup number from the list, or full file path (/b to cancel)")
    except CancelInput:
        return
    path = raw
    if raw.isdigit():
        number = int(raw)
        if not 1 <= number <= len(backups):
            print_error("Invalid backup number.")
            return
        path = backups[number - 1]
    if not confirm("Restoring replaces the current database. Continue"):
        print("Restore cancelled.")
        return
    _report(*backup_service.restore_database(path))


def backup_menu():
    actions = {"1": _backup_now, "2": _list_backups, "3": _restore_backup}
    _run_menu("Backup and Recovery", BACKUP_ITEMS, actions, admin_only=True)


# ----- startup ---------------------------------------------------------------
def _startup_database_check():
    print("\nChecking database connection...")
    if not db_manager.test_connection():
        print_error(f"Cannot connect to the database at {db_manager.db_path}. "
                    "Check the path and file permissions.")
        return False
    try:
        init_database()
        print_success(f"Connected to SQLite database: {db_manager.db_path}")
        for table in ("user", "book", "user_book"):
            columns = db_manager.get_table_info(table)
            print(f"  Table '{table}' ({len(columns)} columns):")
            for column in columns:
                primary = " PRIMARY KEY" if column["pk"] else ""
                print(f"     - {column['name']} {column['type']}{primary}")
            count = db_manager.execute_query(f"SELECT COUNT(*) AS c FROM {table}")[0]["c"]
            print(f"       rows: {count}")
        return True
    except DatabaseError as exc:
        print_error(f"Database initialisation failed: {exc}")
        return False


def run_application():
    """Start the program: set up storage, check the database and show the main menu."""
    print("=" * 60)
    print(" Library Management System")
    print("=" * 60)
    try:
        ensure_directories()
    except OSError as exc:
        print_error(f"Could not create required directories: {exc}")
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    _startup_database_check()
    backup_service.start_auto_backup()
    try:
        main_menu()
    except QuitApplication:
        pass
    except (KeyboardInterrupt, EOFError):
        print("\nInput closed. Exiting.")
    finally:
        backup_service.stop_auto_backup()
        db_manager.close()
    print("Thank you for using the Library Management System. Goodbye!")
    return 0
