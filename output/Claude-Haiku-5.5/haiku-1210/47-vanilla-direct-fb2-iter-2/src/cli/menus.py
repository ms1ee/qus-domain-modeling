"""Multi-level command-line menus for administrators and regular users."""
import functools

from cli.console import (
    CANCEL_WORD,
    ExitRequested,
    MenuItem,
    ask,
    ask_optional,
    ask_secret,
    ask_valid,
    confirm,
    print_error,
    print_header,
    print_info,
    print_result,
    print_table,
    run_menu,
)
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS, LOAN_LIMITS, LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service, is_overdue
from services.data_service import data_service, default_export_path
from services.stats_service import stats_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.database import db_manager
from utils.logger import read_recent_logs
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"), ("Category", "Category"),
    ("Publisher", "Publisher"), ("PublishTime", "Pub. date"), ("NumStorage", "Stock"),
    ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved"),
]
USER_COLUMNS = [
    ("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
    ("tel", "Contact"), ("CreateTime", "Created"),
]
LOAN_COLUMNS = [
    ("StudentId", "Student ID"), ("Name", "Name"), ("BookId", "Book ID"), ("BookName", "Title"),
    ("BorrowTime", "Borrowed"), ("Overdue", "Overdue"),
]
QUEUE_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("QueuePosition", "Queue #"),
    ("StudentId", "Student ID"), ("Name", "Name"),
]
BORROWED_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("Overdue", "Overdue")]
RETURNED_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("ReturnTime", "Returned")]
RESERVED_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("BookingState", "Queue #")]
FREQUENCY_COLUMNS = [("Rank", "Rank"), ("BookId", "Book ID"), ("BookName", "Title"), ("Times", "Times borrowed")]
LOW_STOCK_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("NumStorage", "Stock")]


# ----- decorators -----------------------------------------------------------
def _require_login(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_logged_in():
            print_error("Authentication required. Please log in first.")
            return None
        return func(*args, **kwargs)
    return wrapper


def _require_admin(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_admin():
            print_error("Administrator privileges are required for this function.")
            return None
        return func(*args, **kwargs)
    return wrapper


# ----- helpers ----------------------------------------------------------------
def collect_fields(steps):
    """steps: list of (key, prompt, validator, optional). Returns dict or None when cancelled."""
    values = {}
    for key, prompt, validate, optional in steps:
        value = ask_valid(prompt, validate, optional=optional)
        if value is None:
            print_info("Operation cancelled.")
            return None
        values[key] = value
    return values


def _validate_role(value):
    if value in ("0", "1"):
        return True, ""
    return False, "Enter 1 for administrator or 0 for regular user."


def _current_id():
    return auth_service.current_student_id()


def _show_book_details(book):
    print(f"  Book ID     : {book['BookId']}")
    print(f"  Title       : {book['BookName']}")
    print(f"  Author      : {book['Auth']}")
    print(f"  Category    : {book['Category'] or '-'}")
    print(f"  Publisher   : {book['Publisher'] or '-'}")
    print(f"  Pub. date   : {book['PublishTime'] or '-'}")
    print(f"  Stock       : {book['NumStorage']}")
    print(f"  Available   : {book['NumCanBorrow']}")
    print(f"  Reserved    : {book['NumBookinged']}")


# ----- help ---------------------------------------------------------------------
def show_main_help():
    print_info("Choose an option by its number or shortcut key. 0 exits the program.")
    print_info("Default administrator: student ID 'admin', password 'admin123'.")


def show_input_help():
    print_info("Student ID : 1-20 letters or digits, no spaces or special characters.")
    print_info("Password   : 6-32 characters, no spaces.")
    print_info("Name       : 1-20 characters (Chinese characters, letters, spaces, . ' -).")
    print_info("Contact    : optional phone number or email address (max 30 characters).")
    print_info("Book ID    : 1-30 characters (ISBN recommended): letters, digits, - _ .")
    print_info("Title      : 1-30 characters.  Author: 1-20 characters.")
    print_info("Category   : optional, max 10 characters.  Publisher: optional, max 30 characters.")
    print_info("Date       : YYYY-MM-DD (e.g. 2024-03-15), must be a real calendar date.")
    print_info("Quantity   : non-negative whole number.")
    print_info(f"Type {CANCEL_WORD} at any prompt to cancel the current operation.")


def show_function_help():
    print_info("Regular users: borrow, return, reserve, search books, book status, history.")
    print_info(f"Borrowing limit: {LOAN_LIMITS['user']} books (users), {LOAN_LIMITS['admin']} (administrators).")
    print_info(f"Loan period: {LOAN_PERIOD_DAYS} days; loans past this period are shown as overdue.")
    print_info("Reservations are allowed only when all copies are on loan; they form a queue.")
    print_info("Administrators: book, user, circulation, statistics, data import/export, backup, logs.")


def show_shortcut_help():
    print_info("Each menu item has a number and a letter shortcut, e.g. 'b' for borrow in the user menu.")
    print_info("0 returns to the previous menu. ? shows help for the current menu.")
    print_info("Confirmation is required before deleting books or users.")


def show_quick_start():
    print_info("1. Register a regular account, or log in with the default administrator.")
    print_info("2. Administrators: add books via Book management, then manage users and circulation.")
    print_info("3. Export data to data/export; charts are saved to data/charts; backups to data/backup.")
    print_info(f"Logs are written to {FILE_PATHS['log_dir']}/system.log.")


def help_menu():
    run_menu("HELP", [
        MenuItem("Input format instructions", "f", show_input_help),
        MenuItem("Function descriptions", "d", show_function_help),
        MenuItem("Shortcut key prompts", "s", show_shortcut_help),
        MenuItem("Quick start and default account", "q", show_quick_start),
    ])


# ----- main menu ------------------------------------------------------------------
def login_action():
    print_header("USER LOGIN")
    student_id = ask_valid("Student ID", validator.validate_student_id)
    if student_id is None:
        print_info("Login cancelled.")
        return
    password = ask_valid("Password", validator.validate_password, secret=True)
    if password is None:
        print_info("Login cancelled.")
        return
    ok, message = auth_service.login(student_id, password)
    if not ok:
        print_error(message)
        return
    print_info(message)
    try:
        if auth_service.is_admin():
            admin_menu()
        else:
            user_menu()
    finally:
        auth_service.logout()
        print_info("You have been logged out.")


def register_action():
    print_header("USER REGISTRATION")
    student_id = ask_valid("Student ID (1-20 letters/digits)", validator.validate_student_id)
    if student_id is None:
        print_info("Registration cancelled.")
        return
    name = ask_valid("Name", validator.validate_name)
    if name is None:
        print_info("Registration cancelled.")
        return
    password = ask_valid("Password (6-32 characters)", validator.validate_password, secret=True)
    if password is None:
        print_info("Registration cancelled.")
        return
    confirm_password = ask_secret("Confirm password: ")
    if confirm_password != password:
        print_error("The passwords do not match. Registration cancelled.")
        return
    tel = ask_valid("Contact phone or email (optional)", validator.validate_tel, optional=True)
    if tel is None:
        print_info("Registration cancelled.")
        return
    print_result(user_service.register_user(student_id, name, password, tel or None))


def system_info_action():
    print_header("SYSTEM INFORMATION")
    print(f"  Database mode : {db_mode_manager.mode or 'sqlite'}")
    print(f"  Database file : {db_manager.db_path}")
    print(f"  Connection    : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print("  Table structure:")
    for table, columns in db_manager.get_table_structure().items():
        description = ", ".join(f"{col['name']} {col['type']}" for col in columns)
        print(f"    - {table}: {description}")
    summary = stats_service.get_summary()
    print(f"  Books: {summary['total_books']}   Users: {summary['total_users']}   "
          f"Active loans: {summary['active_loans']}   Reservations: {summary['active_reservations']}")
    print(f"  Log file      : {FILE_PATHS['log_dir']}")
    print(f"  Charts folder : {FILE_PATHS['charts_dir']}")
    print(f"  Backup folder : {FILE_PATHS['backup_dir']}")
    print(f"  Logged in as  : {_current_id() or 'nobody'}")


def exit_action():
    if confirm("Are you sure you want to exit the system?"):
        raise ExitRequested()


def main_menu():
    run_menu(
        "LIBRARY MANAGEMENT SYSTEM - MAIN MENU",
        [
            MenuItem("Login", "l", login_action, submenu=True),
            MenuItem("Register new account", "r", register_action),
            MenuItem("System information", "i", system_info_action),
            MenuItem("Help", "h", help_menu, submenu=True),
            MenuItem("Exit system", "x", exit_action, submenu=True),
        ],
        help_func=show_main_help,
    )


# ----- regular user menu ------------------------------------------------------------
def borrow_action():
    print_header("BORROW A BOOK")
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        print_info("Operation cancelled.")
        return
    print_result(borrow_service.borrow_book(_current_id(), book_id))


def return_action():
    print_header("RETURN A BOOK")
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        print_info("Operation cancelled.")
        return
    print_result(borrow_service.return_book(_current_id(), book_id))


def reserve_action():
    print_header("RESERVE A BOOK")
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        print_info("Operation cancelled.")
        return
    print_result(borrow_service.reserve_book(_current_id(), book_id))


def search_books_action():
    print_header("SEARCH BOOKS")
    print_info("Fill in one or more conditions; leave a condition blank to skip it.")
    title = ask_optional("Title keyword (fuzzy match)")
    author = ask_optional("Author (exact match)")
    category = ask_optional("Category (exact match)")
    book_id = ask_optional("Book ID (exact match)")
    publisher = ask_optional("Publisher (exact match)")
    results = book_service.search_books(
        title=title or None, author=author or None, category=category or None,
        book_id=book_id or None, publisher=publisher or None,
    )
    print_table(results, BOOK_COLUMNS)
    print_info(f"{len(results)} book(s) found.")


def book_status_action():
    print_header("BOOK STATUS")
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        print_info("Operation cancelled.")
        return
    status = book_service.get_book_status(book_id)
    if status is None:
        print_error("Book not found.")
        return
    _show_book_details(status["book"])
    print("\n  Current loans:")
    loans = status["loans"]
    for loan in loans:
        loan["Overdue"] = "Yes" if is_overdue(loan["BorrowTime"]) else "No"
    print_table(loans, [("StudentId", "Student ID"), ("BorrowTime", "Borrowed"), ("Overdue", "Overdue")])
    print("\n  Reservation queue:")
    print_table(status["queue"], [("QueuePosition", "Queue #"), ("StudentId", "Student ID")])


def my_history_action():
    print_header("MY CIRCULATION HISTORY")
    history = borrow_service.get_user_history(_current_id())
    print("  Currently borrowed:")
    print_table(history["borrowed"], BORROWED_COLUMNS)
    print("\n  Reserved (waiting in queue):")
    print_table(history["reserved"], RESERVED_COLUMNS)
    print("\n  Past records (returned):")
    print_table(history["returned"], RETURNED_COLUMNS)


@_require_login
def user_menu():
    run_menu(
        "REGULAR USER MENU",
        [
            MenuItem("Borrow a book", "b", borrow_action),
            MenuItem("Return a book", "t", return_action),
            MenuItem("Reserve an unavailable book", "v", reserve_action),
            MenuItem("Search books", "s", search_books_action),
            MenuItem("Book status and circulation details", "d", book_status_action),
            MenuItem("My circulation history", "m", my_history_action),
        ],
        help_func=show_function_help,
    )


# ----- administrator menu -------------------------------------------------------------
@_require_admin
def admin_menu():
    run_menu(
        "ADMINISTRATOR MENU",
        [
            MenuItem("Book management", "k", book_menu, submenu=True),
            MenuItem("User management", "u", user_management_menu, submenu=True),
            MenuItem("Circulation management", "c", circulation_menu, submenu=True),
            MenuItem("System statistics", "z", statistics_menu, submenu=True),
            MenuItem("Data import / export", "e", data_menu, submenu=True),
            MenuItem("Backup and recovery", "g", backup_menu, submenu=True),
            MenuItem("System logs", "l", show_logs_action),
            MenuItem("Regular user functions", "p", user_menu, submenu=True),
        ],
        help_func=show_function_help,
    )


# ----- book management ------------------------------------------------------------------
@_require_admin
def book_menu():
    run_menu(
        "BOOK MANAGEMENT",
        [
            MenuItem("Add a new book", "a", add_book_action),
            MenuItem("Update book information", "u", update_book_action),
            MenuItem("Delete a book", "d", delete_book_action),
            MenuItem("Search books (multi-condition)", "s", search_books_action),
            MenuItem("Book status and circulation details", "t", book_status_action),
            MenuItem("List all books", "l", list_books_action),
        ],
        help_func=show_input_help,
    )


def add_book_action():
    print_header("ADD NEW BOOK")
    book_id = ask_valid("Book ID (ISBN recommended)", validator.validate_book_id)
    if book_id is None:
        print_info("Operation cancelled.")
        return
    if book_service.get_book_by_id(book_id) is not None:
        print_error(f"Book ID '{book_id}' already exists.")
        return
    values = collect_fields([
        ("book_name", "Book title", validator.validate_book_name, False),
        ("auth", "Author", validator.validate_author, False),
        ("category", "Category (optional)", validator.validate_category, True),
        ("publisher", "Publisher (optional)", validator.validate_publisher, True),
        ("publish_time", "Publication date YYYY-MM-DD (optional)", validator.validate_publish_time, True),
        ("num_storage", "Stock quantity", validator.validate_quantity, False),
    ])
    if values is None:
        return
    print_result(book_service.add_book(
        book_name=values["book_name"],
        book_id=book_id,
        auth=values["auth"],
        category=values["category"] or None,
        publisher=values["publisher"] or None,
        publish_time=values["publish_time"] or None,
        num_storage=int(values["num_storage"]),
    ))


def update_book_action():
    print_header("UPDATE BOOK INFORMATION")
    book_id = ask_valid("Book ID to update", validator.validate_book_id)
    if book_id is None:
        print_info("Operation cancelled.")
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error("Book not found.")
        return
    _show_book_details(book)
    print("\n  1. Title  2. Author  3. Category  4. Publisher  5. Publication date  6. Stock quantity")
    fields = {
        "1": ("book_name", "Book title", validator.validate_book_name, False),
        "2": ("auth", "Author", validator.validate_author, False),
        "3": ("category", "Category", validator.validate_category, True),
        "4": ("publisher", "Publisher", validator.validate_publisher, True),
        "5": ("publish_time", "Publication date", validator.validate_publish_time, True),
        "6": ("num_storage", "Stock quantity", validator.validate_quantity, False),
    }
    choice = ask("  Select the field to change: ")
    if choice not in fields:
        print_error("Invalid field selection.")
        return
    key, label, validate, optional = fields[choice]
    value = ask_valid(f"New {label}" + (" (Enter to clear)" if optional else ""), validate, optional=optional)
    if value is None:
        print_info("Operation cancelled.")
        return
    print_result(book_service.update_book(book_id, **{key: value}))


def delete_book_action():
    print_header("DELETE A BOOK")
    book_id = ask_valid("Book ID to delete", validator.validate_book_id)
    if book_id is None:
        print_info("Operation cancelled.")
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error("Book not found.")
        return
    print_info(f"Book to delete: '{book['BookName']}' ({book['BookId']})")
    if not confirm("Permanently delete this book? This cannot be undone"):
        print_info("Deletion cancelled.")
        return
    print_result(book_service.delete_book(book_id))


def list_books_action():
    print_header("ALL BOOKS")
    books = book_service.get_all_books()
    print_table(books, BOOK_COLUMNS)
    print_info(f"Total: {len(books)} book(s).")


# ----- user management ----------------------------------------------------------------------
@_require_admin
def user_management_menu():
    run_menu(
        "USER MANAGEMENT",
        [
            MenuItem("List all users", "l", list_users_action),
            MenuItem("Register a new user", "r", register_action),
            MenuItem("Update user information", "u", update_user_action),
            MenuItem("Change user permission level", "p", change_permission_action),
            MenuItem("Delete a user", "d", delete_user_action),
        ],
    )


def list_users_action():
    print_header("ALL USERS")
    rows = []
    for user in user_service.get_all_users():
        rows.append({
            "StudentId": user["StudentId"],
            "Name": user["Name"],
            "Role": "Administrator" if int(user["IsAdmin"] or 0) else "Regular",
            "tel": user["tel"],
            "CreateTime": user["CreateTime"],
        })
    print_table(rows, USER_COLUMNS)
    print_info(f"Total: {len(rows)} user(s).")


def update_user_action():
    print_header("UPDATE USER INFORMATION")
    student_id = ask_valid("Student ID", validator.validate_student_id)
    if student_id is None:
        print_info("Operation cancelled.")
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_error("User not found.")
        return
    print(f"  Name: {user['Name']}   Contact: {user['tel'] or '-'}")
    print("  1. Name  2. Password  3. Contact")
    choice = ask("  Select the field to change: ")
    if choice == "1":
        value = ask_valid("New name", validator.validate_name)
        if value is None:
            return
        print_result(user_service.update_user(student_id, name=value))
    elif choice == "2":
        value = ask_valid("New password (6-32 characters)", validator.validate_password, secret=True)
        if value is None:
            return
        print_result(user_service.update_user(student_id, password=value))
    elif choice == "3":
        value = ask_valid("New contact (Enter to clear)", validator.validate_tel, optional=True)
        if value is None:
            return
        print_result(user_service.update_user(student_id, tel=value))
    else:
        print_error("Invalid field selection.")


def change_permission_action():
    print_header("CHANGE USER PERMISSION")
    student_id = ask_valid("Student ID", validator.validate_student_id)
    if student_id is None:
        print_info("Operation cancelled.")
        return
    if student_id == _current_id():
        print_error("You cannot change your own permission level.")
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_error("User not found.")
        return
    current = "Administrator" if int(user["IsAdmin"] or 0) else "Regular user"
    print(f"  Current role: {current}")
    value = ask_valid("New role (1 = administrator, 0 = regular user)", _validate_role)
    if value is None:
        return
    if not confirm("Apply this permission change?"):
        print_info("Change cancelled.")
        return
    print_result(user_service.set_admin(student_id, value == "1"))


def delete_user_action():
    print_header("DELETE A USER")
    student_id = ask_valid("Student ID to delete", validator.validate_student_id)
    if student_id is None:
        print_info("Operation cancelled.")
        return
    if student_id == _current_id():
        print_error("You cannot delete the account you are logged in with.")
        return
    if user_service.get_user_by_id(student_id) is None:
        print_error("User not found.")
        return
    if not confirm(f"Permanently delete user '{student_id}' and their reservations?"):
        print_info("Deletion cancelled.")
        return
    print_result(user_service.delete_user(student_id))


# ----- circulation management ------------------------------------------------------------------
@_require_admin
def circulation_menu():
    run_menu(
        "CIRCULATION MANAGEMENT",
        [
            MenuItem("List all active loans", "l", list_loans_action),
            MenuItem("View reservation queues", "q", list_queues_action),
            MenuItem("Borrow a book on behalf of a user", "b", admin_borrow_action),
            MenuItem("Return a book on behalf of a user", "t", admin_return_action),
        ],
    )


def list_loans_action():
    print_header("ACTIVE LOANS")
    loans = borrow_service.get_active_loans()
    print_table(loans, LOAN_COLUMNS)
    overdue = sum(1 for loan in loans if loan["Overdue"] == "Yes")
    print_info(f"{len(loans)} active loan(s), {overdue} overdue.")


def list_queues_action():
    print_header("RESERVATION QUEUES")
    print_table(borrow_service.get_reservation_queues(), QUEUE_COLUMNS)


def admin_borrow_action():
    print_header("BORROW ON BEHALF OF A USER")
    student_id = ask_valid("Student ID of the borrower", validator.validate_student_id)
    if student_id is None:
        print_info("Operation cancelled.")
        return
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        print_info("Operation cancelled.")
        return
    print_result(borrow_service.borrow_book(student_id, book_id))


def admin_return_action():
    print_header("RETURN ON BEHALF OF A USER")
    student_id = ask_valid("Student ID of the borrower", validator.validate_student_id)
    if student_id is None:
        print_info("Operation cancelled.")
        return
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        print_info("Operation cancelled.")
        return
    print_result(borrow_service.return_book(student_id, book_id))


# ----- statistics -----------------------------------------------------------------------------
@_require_admin
def statistics_menu():
    run_menu(
        "SYSTEM STATISTICS",
        [
            MenuItem("Summary, low stock and circulation ranking", "s", show_statistics_action),
            MenuItem("Generate statistical charts (PNG)", "c", generate_charts_action),
        ],
    )


def show_statistics_action():
    print_header("SYSTEM STATISTICS")
    summary = stats_service.get_summary()
    print(f"  Total books          : {summary['total_books']}")
    print(f"  Total users          : {summary['total_users']}")
    print(f"  Total copies         : {summary['total_copies']}")
    print(f"  Available copies     : {summary['available_copies']}")
    print(f"  Current loans        : {summary['active_loans']}")
    print(f"  Current reservations : {summary['active_reservations']}")

    print(f"\n  Books with insufficient stock (fewer than {LOW_STOCK_THRESHOLD} copies):")
    print_table(stats_service.get_low_stock_books(), LOW_STOCK_COLUMNS)

    print("\n  Circulation frequency (most circulated first):")
    ranking = []
    for index, row in enumerate(stats_service.get_circulation_frequency(), start=1):
        ranking.append({"Rank": index, "BookId": row["BookId"], "BookName": row["BookName"], "Times": row["Times"]})
    print_table(ranking, FREQUENCY_COLUMNS)


def generate_charts_action():
    print_header("GENERATE CHARTS")
    removed = chart_generator.remove_old_charts()
    if removed:
        print_info(f"Removed {removed} outdated chart file(s).")
    paths = stats_service.generate_charts()
    if not paths:
        print_error("No charts were generated (no data available or matplotlib is missing).")
        return
    for path in paths:
        print_info(f"Saved: {path}")


# ----- data import / export ------------------------------------------------------------------------
@_require_admin
def data_menu():
    run_menu(
        "DATA IMPORT / EXPORT",
        [
            MenuItem("Export users to CSV", "u", export_users_action),
            MenuItem("Export books to JSON", "b", export_books_action),
            MenuItem("Import users or books from JSON/CSV", "i", import_action),
        ],
    )


def export_users_action():
    print_header("EXPORT USERS (CSV)")
    default = default_export_path("users.csv")
    path = ask(f"Output file [{default}]: ") or default
    print_result(data_service.export_users_csv(path))


def export_books_action():
    print_header("EXPORT BOOKS (JSON)")
    default = default_export_path("books.json")
    path = ask(f"Output file [{default}]: ") or default
    print_result(data_service.export_books_json(path))


def import_action():
    print_header("IMPORT DATA")
    print_info("Supported formats: .json (list or object with lists) and .csv with header row.")
    print_info("Records with a StudentId column are imported as users; BookId as books.")
    path = ask("Path to the data file: ")
    if not path:
        print_info("Import cancelled.")
        return
    print_result(data_service.import_file(path))


# ----- backup and recovery ----------------------------------------------------------------------------
@_require_admin
def backup_menu():
    run_menu(
        "BACKUP AND RECOVERY",
        [
            MenuItem("Create backup now", "c", backup_now_action),
            MenuItem("Restore from a backup file", "r", restore_action),
            MenuItem("List backup files", "l", list_backups_action),
        ],
    )


def backup_now_action():
    print_header("CREATE BACKUP")
    path = backup_service.backup_database()
    if path:
        print_info(f"Backup created: {path}")
    else:
        print_error("Backup failed. See logs/system.log for details.")


def list_backups_action():
    print_header("BACKUP FILES")
    backups = backup_service.list_backups()
    if not backups:
        print_info("No backup files found.")
    for path in backups:
        print(f"  {path}")


def restore_action():
    print_header("RESTORE DATABASE")
    list_backups_action()
    path = ask("\n  Backup file path (Enter = latest backup): ")
    if not path:
        path = backup_service.latest_backup()
        if not path:
            print_error("No backup files are available.")
            return
    if not confirm("Restoring overwrites the current database. Continue?"):
        print_info("Restore cancelled.")
        return
    print_result(backup_service.restore_database(path))


def show_logs_action():
    print_header("RECENT SYSTEM LOGS")
    lines = read_recent_logs(30)
    if lines is None:
        print_error("The log file is missing or cannot be read.")
    elif not lines:
        print_info("The log file is empty.")
    else:
        for line in lines:
            print(f"  {line}")
