"""Interactive command-line application: menus and user-facing flows."""
import functools

from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS
from cli import help_text
from cli.console import (
    ExitRequested,
    ask_field,
    confirm,
    pause,
    print_header,
    print_rows,
    prompt,
)
from cli.menu import EXIT_MENU, Menu, MenuItem
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import db_manager
from utils.logger import read_recent_logs
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"),
    ("Category", "Category"), ("Publisher", "Publisher"), ("PublishTime", "Publish Date"),
    ("NumStorage", "Stock"), ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved"),
]
USER_COLUMNS = [
    ("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
    ("tel", "Contact"), ("CreateTime", "Created"),
]
LOAN_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrow Date"),
    ("DueDate", "Due Date"), ("Overdue", "Overdue"),
]
ACTIVE_LOAN_COLUMNS = [
    ("StudentId", "Student ID"), ("Name", "Borrower"), ("BookId", "Book ID"),
    ("BookName", "Title"), ("BorrowTime", "Borrow Date"), ("DueDate", "Due Date"),
    ("Overdue", "Overdue"),
]
RESERVATION_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("BookingState", "Queue No."),
]
RESERVATION_QUEUE_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("BookingState", "Queue No."),
    ("StudentId", "Student ID"), ("Name", "Name"),
]
PAST_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
    ("ReturnTime", "Returned"),
]


# ----- permission helpers ------------------------------------------------------
def _require_login():
    user = auth_service.current_user
    if user is None:
        print("Authentication required: please log in first.")
    return user


def _require_admin():
    if not auth_service.is_admin():
        print("Permission denied: administrator privileges are required.")
        return False
    return True


def admin_only(func):
    """Decorator: verify administrator permission before running a menu action."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not _require_admin():
            return None
        return func(*args, **kwargs)
    return wrapper


def _show_book_rows(rows):
    print_rows(rows, BOOK_COLUMNS)


# ----- authentication and registration -----------------------------------------
def login_flow():
    print_header("USER LOGIN")
    student_id = ask_field("Student ID", validator.validate_student_id)
    password = ask_field("Password", None, secret=True)
    ok, message = auth_service.login(student_id, password)
    print(message)
    if not ok:
        pause()
        return
    try:
        if auth_service.is_admin():
            run_admin_menu()
        else:
            run_user_menu("Logout")
    finally:
        auth_service.logout()
        print("You have been logged out.")


def _ask_new_password():
    while True:
        first = ask_field("Password (6-32 characters)", validator.validate_password, secret=True)
        second = ask_field("Confirm password", validator.validate_password, secret=True)
        if first != second:
            print("  Passwords do not match. Please try again.")
            continue
        return first


def register_flow():
    print_header("USER REGISTRATION")
    print("Enter your details. Type /cancel at any prompt to abort.")
    student_id = ask_field("Student ID (letters/digits, max 20)", validator.validate_student_id)
    name = ask_field("Name (max 20 characters)", validator.validate_name)
    password = _ask_new_password()
    tel = ask_field("Contact (phone or e-mail)", lambda v: validator.validate_contact(v), optional=True)
    ok, message = user_service.register_user(student_id, name, password, tel)
    print(message)


# ----- regular user functions --------------------------------------------------
def borrow_flow():
    user = _require_login()
    if user is None:
        return
    print_header("BORROW A BOOK")
    book_id = ask_field("Book ID", validator.validate_book_id)
    ok, message = borrow_service.borrow_book(user["StudentId"], book_id)
    print(message)


def return_flow():
    user = _require_login()
    if user is None:
        return
    print_header("RETURN A BOOK")
    student_id = user["StudentId"]
    if auth_service.is_admin():
        student_id = ask_field(
            "Borrower student ID (Enter for your own account)", validator.validate_student_id,
            optional=True,
        ) or student_id
    book_id = ask_field("Book ID", validator.validate_book_id)
    ok, message = borrow_service.return_book(student_id, book_id)
    print(message)


def reserve_flow():
    user = _require_login()
    if user is None:
        return
    print_header("RESERVE A BOOK")
    print("Reservations are only accepted for books that are currently out of stock.")
    book_id = ask_field("Book ID", validator.validate_book_id)
    ok, message = borrow_service.reserve_book(user["StudentId"], book_id)
    print(message)


def history_flow():
    user = _require_login()
    if user is None:
        return
    data = borrow_service.get_user_history(user["StudentId"])
    if data is None:
        print("Permission denied: unable to load this history.")
        return
    print_header("CURRENT BORROWINGS")
    print_rows(data["current"], LOAN_COLUMNS)
    print_header("RESERVATIONS")
    print_rows(data["reservations"], RESERVATION_COLUMNS)
    print_header("PAST RECORDS")
    print_rows(data["past"], PAST_COLUMNS)


def _search_books(kind):
    if kind == "title":
        keyword = ask_field("Title keyword (partial match)", validator.validate_book_title)
        rows = book_service.search_by_title(keyword)
    elif kind == "author":
        keyword = ask_field("Author (exact name)", validator.validate_author)
        rows = book_service.search_by_author(keyword)
    elif kind == "category":
        keyword = ask_field("Category", lambda v: validator.validate_category(v, required=True))
        rows = book_service.search_by_category(keyword)
    elif kind == "id":
        keyword = ask_field("Book ID (exact)", validator.validate_book_id)
        rows = book_service.search_by_id(keyword)
    else:
        keyword = ask_field("Publisher (exact name)", lambda v: validator.validate_publisher(v, required=True))
        rows = book_service.search_by_publisher(keyword)
    _show_book_rows(rows)


def _list_all_books():
    _show_book_rows(book_service.get_all_books())


def run_search_menu():
    Menu("SEARCH BOOKS", [
        MenuItem("By title (fuzzy match)", lambda: _search_books("title"), "t"),
        MenuItem("By author (exact)", lambda: _search_books("author"), "a"),
        MenuItem("By category", lambda: _search_books("category"), "c"),
        MenuItem("By book ID (exact)", lambda: _search_books("id"), "i"),
        MenuItem("By publisher", lambda: _search_books("publisher"), "p"),
        MenuItem("List all books", _list_all_books, "l"),
    ]).run()


def book_status_flow():
    print_header("BOOK STATUS")
    book_id = ask_field("Book ID", validator.validate_book_id)
    status = book_service.get_book_status(book_id)
    if status is None:
        print("Book not found.")
        return
    book = status["book"]
    print(f"  Title      : {book['BookName']}")
    print(f"  Book ID    : {book['BookId']}")
    print(f"  Author     : {book['Auth']}")
    print(f"  Category   : {book['Category'] or '-'}")
    print(f"  Publisher  : {book['Publisher'] or '-'}")
    print(f"  Published  : {book['PublishTime'] or '-'}")
    print(f"  Stock      : {book['NumStorage']}")
    print(f"  Available  : {book['NumCanBorrow']}")
    print(f"  Reserved   : {book['NumBookinged']}")
    print(f"  Returned records: {status['returned_count']}")
    print("  Current loans:")
    print_rows(status["active_loans"], [("StudentId", "Student ID"), ("Name", "Borrower"), ("BorrowTime", "Borrow Date")])
    print("  Reservation queue:")
    print_rows(status["reservations"], [("BookingState", "Queue No."), ("StudentId", "Student ID"), ("Name", "Name")])


def run_query_menu():
    Menu("QUERY", [
        MenuItem("Search books", run_search_menu, "s"),
        MenuItem("Book status and circulation", book_status_flow, "t"),
        MenuItem("My circulation history", history_flow, "m"),
    ]).run()


def run_user_menu(back_label="Logout"):
    Menu("USER MENU", [
        MenuItem("Borrow a book", borrow_flow, "b"),
        MenuItem("Return a book", return_flow, "r"),
        MenuItem("Reserve a book (queue when out of stock)", reserve_flow, "v"),
        MenuItem("Query books and records", run_query_menu, "s"),
    ], back_label=back_label).run()


# ----- administrator functions -------------------------------------------------
@admin_only
def list_users():
    rows = []
    for user in user_service.get_all_users():
        rows.append({
            "StudentId": user["StudentId"],
            "Name": user["Name"],
            "Role": "Administrator" if int(user["IsAdmin"] or 0) == 1 else "Regular",
            "tel": user["tel"],
            "CreateTime": user["CreateTime"],
        })
    print_rows(rows, USER_COLUMNS)


@admin_only
def update_user_flow():
    print_header("UPDATE USER")
    student_id = ask_field("Student ID of the user", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("User not found.")
        return
    print(f"  Current name: {user['Name']}  contact: {user['tel'] or '-'}")
    name = ask_field("New name", validator.validate_name, optional=True)
    password = ask_field("New password", validator.validate_password, secret=True, optional=True)
    tel = ask_field("New contact", lambda v: validator.validate_contact(v), optional=True)
    ok, message = user_service.update_user(student_id, name=name, password=password, tel=tel)
    print(message)


@admin_only
def delete_user_flow():
    print_header("DELETE USER")
    student_id = ask_field("Student ID of the user", validator.validate_student_id)
    if user_service.get_user_by_id(student_id) is None:
        print("User not found.")
        return
    if not confirm(f"Are you sure you want to delete user '{student_id}'? This cannot be undone"):
        print("Deletion cancelled.")
        return
    ok, message = user_service.delete_user(student_id)
    print(message)


@admin_only
def privilege_flow():
    print_header("USER PRIVILEGE SETTINGS")
    student_id = ask_field("Student ID of the user", validator.validate_student_id)
    if user_service.get_user_by_id(student_id) is None:
        print("User not found.")
        return
    role = ask_field("New role (1 = Administrator, 0 = Regular user)",
                     lambda v: (v in ("0", "1"), "Enter 0 or 1."))
    ok, message = user_service.set_admin_flag(student_id, role == "1")
    print(message)


@admin_only
def add_book_flow():
    print_header("ADD BOOK")
    book_id = ask_field("Book ID (ISBN recommended, max 30)", validator.validate_book_id)
    if book_service.get_book_by_id(book_id) is not None:
        print("Book ID already exists.")
        return
    title = ask_field("Title (max 30)", validator.validate_book_title)
    author = ask_field("Author (max 20)", validator.validate_author)
    category = ask_field("Category (max 10)", lambda v: validator.validate_category(v), optional=True)
    publisher = ask_field("Publisher (max 30)", lambda v: validator.validate_publisher(v), optional=True)
    publish_time = ask_field("Publication date (YYYY-MM-DD)",
                             lambda v: validator.validate_date(v, required=False), optional=True)
    stock = ask_field("Stock quantity", validator.validate_non_negative_int, optional=True) or "0"
    ok, message = book_service.add_book(
        book_name=title, book_id=book_id, auth=author, category=category,
        publisher=publisher, publish_time=publish_time, num_storage=stock,
    )
    print(message)


@admin_only
def update_book_flow():
    print_header("UPDATE BOOK")
    book_id = ask_field("Book ID", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("Book not found.")
        return
    print("  Leave a field empty (Enter) to keep its current value.")
    changes = {}
    title = ask_field(f"Title [{book['BookName']}]", validator.validate_book_title, optional=True)
    author = ask_field(f"Author [{book['Auth']}]", validator.validate_author, optional=True)
    category = ask_field(f"Category [{book['Category'] or '-'}]",
                         lambda v: validator.validate_category(v), optional=True)
    publisher = ask_field(f"Publisher [{book['Publisher'] or '-'}]",
                          lambda v: validator.validate_publisher(v), optional=True)
    publish_time = ask_field(f"Publication date [{book['PublishTime'] or '-'}]",
                             lambda v: validator.validate_date(v, required=False), optional=True)
    stock = ask_field(f"Stock quantity [{book['NumStorage']}]",
                      validator.validate_non_negative_int, optional=True)
    for key, value in (("book_name", title), ("auth", author), ("category", category),
                       ("publisher", publisher), ("publish_time", publish_time),
                       ("num_storage", stock)):
        if value is not None:
            changes[key] = value
    if not changes:
        print("No changes entered.")
        return
    ok, message = book_service.update_book(book_id, **changes)
    print(message)


@admin_only
def delete_book_flow():
    print_header("DELETE BOOK")
    book_id = ask_field("Book ID", validator.validate_book_id)
    if book_service.get_book_by_id(book_id) is None:
        print("Book not found.")
        return
    if not confirm(f"Delete book '{book_id}'? Only books without circulation records can be deleted"):
        print("Deletion cancelled.")
        return
    ok, message = book_service.delete_book(book_id)
    print(message)


@admin_only
def active_loans_view(only_overdue=False):
    rows = borrow_service.get_active_loans()
    if only_overdue:
        rows = [row for row in rows if row["Overdue"] == "Yes"]
    print_rows(rows, ACTIVE_LOAN_COLUMNS)


@admin_only
def reservation_queue_view():
    print_rows(borrow_service.get_active_reservations(), RESERVATION_QUEUE_COLUMNS)


@admin_only
def show_totals():
    totals = stats_service.get_totals()
    print(f"  Total books        : {totals['total_books']}")
    print(f"  Total users        : {totals['total_users']}")
    print(f"  Current loans      : {totals['active_loans']}")
    print(f"  Reservations       : {totals['reservations']}")
    print(f"  Copies in stock    : {totals['total_copies']}")
    print(f"  Copies available   : {totals['available_copies']}")


@admin_only
def show_low_stock():
    print("  Books with stock below 3:")
    print_rows(stats_service.get_low_stock_books(),
               [("BookName", "Title"), ("BookId", "Book ID"), ("NumStorage", "Current Stock")])


@admin_only
def show_frequency():
    print_rows(stats_service.get_circulation_frequency(),
               [("BookId", "Book ID"), ("BookName", "Title"), ("times", "Circulation Count")])


@admin_only
def generate_charts_flow():
    paths = stats_service.generate_charts()
    if not paths:
        print("No charts were generated (no data, or matplotlib is unavailable).")
        return
    for path in paths:
        print(f"  Saved chart: {path}")


@admin_only
def export_users_action():
    path = data_io_service.export_users_csv()
    print(f"Users exported to: {path}" if path else "Export failed: check the output directory permissions.")


@admin_only
def export_books_action():
    path = data_io_service.export_books_json()
    print(f"Books exported to: {path}" if path else "Export failed: check the output directory permissions.")


@admin_only
def import_books_action():
    path = ask_field("Path to a .json or .csv book file")
    ok, message = data_io_service.import_books(path)
    print(message)


@admin_only
def import_users_action():
    path = ask_field("Path to a .json or .csv user file")
    ok, message = data_io_service.import_users(path)
    print(message)


@admin_only
def backup_now_action():
    path = backup_service.backup_database()
    print(f"Backup created: {path}" if path else "Backup failed: see the system log for details.")


@admin_only
def restore_action():
    backups = backup_service.list_backups()
    if backups:
        print("  Available backups:")
        for path in backups[:10]:
            print(f"    {path}")
    path = ask_field("Backup file to restore")
    if not confirm("Restoring replaces the current database. Continue"):
        print("Restore cancelled.")
        return
    ok, message = backup_service.restore_database(path)
    print(message)


@admin_only
def view_log_action():
    lines = read_recent_logs(30)
    if lines is None:
        print("The system log could not be read.")
        return
    if not lines:
        print("The system log is empty.")
        return
    for line in lines:
        print(line)


@admin_only
def run_user_management():
    Menu("USER MANAGEMENT", [
        MenuItem("List all users", list_users, "l"),
        MenuItem("Register a new user", register_flow, "n"),
        MenuItem("Update user information", update_user_flow, "u"),
        MenuItem("Delete user (with confirmation)", delete_user_flow, "d"),
        MenuItem("Set user privilege level", privilege_flow, "p"),
    ]).run()


@admin_only
def run_book_management():
    Menu("BOOK MANAGEMENT", [
        MenuItem("Add a book", add_book_flow, "a"),
        MenuItem("Update book information", update_book_flow, "u"),
        MenuItem("Delete a book (with confirmation)", delete_book_flow, "d"),
        MenuItem("Search books", run_search_menu, "s"),
        MenuItem("Book status and circulation", book_status_flow, "t"),
        MenuItem("List all books", _list_all_books, "l"),
    ]).run()


@admin_only
def run_circulation_menu():
    Menu("CIRCULATION MANAGEMENT", [
        MenuItem("Active loans", lambda: active_loans_view(False), "l"),
        MenuItem("Overdue items", lambda: active_loans_view(True), "o"),
        MenuItem("Process a return", return_flow, "r"),
        MenuItem("Reservation queues", reservation_queue_view, "v"),
    ]).run()


@admin_only
def run_statistics_menu():
    Menu("SYSTEM STATISTICS", [
        MenuItem("Totals (books, users, loans, reservations)", show_totals, "t"),
        MenuItem("Insufficient stock (fewer than 3)", show_low_stock, "w"),
        MenuItem("Circulation frequency", show_frequency, "f"),
        MenuItem("Generate statistical charts (PNG)", generate_charts_flow, "c"),
    ]).run()


@admin_only
def run_data_menu():
    Menu("DATA IMPORT / EXPORT, BACKUP AND LOG", [
        MenuItem("Export users (CSV)", export_users_action, "e"),
        MenuItem("Export books (JSON)", export_books_action, "j"),
        MenuItem("Import books (JSON or CSV)", import_books_action, "i"),
        MenuItem("Import users (JSON or CSV)", import_users_action, "m"),
        MenuItem("Back up database now", backup_now_action, "k"),
        MenuItem("Restore database from backup", restore_action, "r"),
        MenuItem("View recent system log", view_log_action, "l"),
    ]).run()


@admin_only
def run_admin_menu():
    Menu("ADMINISTRATOR MENU", [
        MenuItem("User management", run_user_management, "u"),
        MenuItem("Book management", run_book_management, "k"),
        MenuItem("Circulation management", run_circulation_menu, "c"),
        MenuItem("System statistics", run_statistics_menu, "s"),
        MenuItem("Data import/export, backup and log", run_data_menu, "d"),
        MenuItem("Regular user functions", lambda: run_user_menu("Back"), "p"),
    ], back_label="Logout").run()


# ----- system information and help --------------------------------------------
def show_system_info():
    print_header("SYSTEM INFORMATION")
    print(f"  Database mode    : {db_mode_manager.current_mode()}")
    print(f"  Database file    : {db_manager.db_path}")
    print(f"  Connection       : {'OK' if db_manager.test_connection() else 'FAILED'}")
    totals = stats_service.get_totals()
    print(f"  Users / books    : {totals['total_users']} / {totals['total_books']}")
    print(f"  Active loans     : {totals['active_loans']}")
    print(f"  Log file         : {FILE_PATHS['log_file']}")
    print(f"  Backup directory : {FILE_PATHS['backup_dir']}")
    print(f"  Charts directory : {FILE_PATHS['charts_dir']}")
    pause()


def run_help_menu():
    Menu("HELP", [
        MenuItem("Input format instructions", _help_action(help_text.show_input_format_help), "i"),
        MenuItem("Function descriptions", _help_action(help_text.show_function_help), "f"),
        MenuItem("Shortcut keys", _help_action(help_text.show_shortcut_help), "k"),
    ]).run()


def _help_action(func):
    def _run():
        func()
        pause()
    return _run


def _exit_system():
    raise ExitRequested()


def run_application():
    """Show the main menu until the user exits."""
    Menu("MAIN MENU", [
        MenuItem("User login", login_flow, "l"),
        MenuItem("User registration", register_flow, "r"),
        MenuItem("System information", show_system_info, "i"),
        MenuItem("Help", run_help_menu, "h"),
        MenuItem("Exit system", _exit_system, "x"),
    ], back_label="Exit system").run()
