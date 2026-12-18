"""Multi-level command-line menus for administrators and regular users."""
import functools

from cli.io_utils import (
    CancelInput,
    ExitApplication,
    confirm,
    print_table,
    prompt_optional,
    prompt_required,
    prompt_secret,
    prompt_secret_optional,
    read_menu_choice,
    read_secret,
    read_text,
)
from config import settings
from config.database_mode import db_mode_manager
from services.auth_service import auth_service
from services.backup_service import create_backup, list_backups, restore_backup
from services.book_service import book_service
from services.borrow_service import borrow_service, due_date_for, is_overdue
from services.data_io_service import export_books_json, export_users_csv, import_books, import_users
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import db_manager
from utils.logger import log_error, log_operation, read_recent_logs
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"),
    ("Category", "Category"), ("Publisher", "Publisher"), ("PublishTime", "Published"),
    ("NumStorage", "Stock"), ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved"),
]
USER_COLUMNS = [
    ("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
    ("tel", "Contact"), ("CreateTime", "Created"),
]


# ---------------------------------------------------------------- helpers

def admin_only(handler):
    """Decorator enforcing administrator permissions before running a handler."""
    @functools.wraps(handler)
    def wrapper(*args, **kwargs):
        user = auth_service.current_user
        if user is None or not user["IsAdmin"]:
            print("Access denied: administrator privileges are required for this function.")
            log_operation("access denied", user["StudentId"] if user else "anonymous", handler.__name__)
            return None
        return handler(*args, **kwargs)
    return wrapper


def run_menu(title, options, back_label="Back"):
    """Show a menu until the user goes back. options: (number, shortcut, label, handler)."""
    while True:
        print(f"\n=== {title} ===")
        for number, shortcut, label, _ in options:
            print(f"  {number}. {label:<38} [{shortcut}]")
        print(f"  0. {back_label}")
        print("  h. Shortcut key help")
        choice = read_menu_choice()
        if choice == "":
            continue
        if choice == "0":
            return
        if choice == "h":
            show_shortcut_help()
            continue
        selected = None
        for item in options:
            if choice == str(item[0]) or choice == item[1]:
                selected = item
                break
        if selected is None:
            print("Unknown option. Enter the number or the shortcut letter shown in brackets.")
            continue
        try:
            selected[3]()
        except CancelInput:
            print("Action cancelled. Returning to the menu.")
        except ExitApplication:
            raise
        except Exception as exc:  # keep the program running on unexpected errors
            log_error(f"menu: {title}", repr(exc))
            print("An unexpected error occurred, but the system is still running. Please try again.")


def _role_rows(users):
    return [dict(u, Role="Administrator" if u["IsAdmin"] else "Regular user") for u in users]


def _new_student_id(value):
    ok, message = validator.validate_student_id(value)
    if not ok:
        return ok, message
    if user_service.get_user_by_id(value) is not None:
        return False, "This student ID is already registered."
    return True, ""


def _new_book_id(value):
    ok, message = validator.validate_book_id(value)
    if not ok:
        return ok, message
    if book_service.get_book_by_id(value) is not None:
        return False, "This book ID already exists."
    return True, ""


def _prompt_new_password():
    while True:
        password = prompt_secret("Password (6-32 characters)", validator.validate_password)
        confirmation = read_secret("Confirm password: ")
        if password == confirmation:
            return password
        print("  Passwords do not match. Please try again.")


def _non_empty(message):
    return lambda value: (value != "", message)


# ---------------------------------------------------------------- main menu

def do_login():
    student_id = prompt_required("Student ID", validator.validate_student_id)
    password = prompt_secret("Password", _non_empty("Password cannot be empty."))
    ok, message = auth_service.login(student_id, password)
    print(message)
    if not ok:
        return
    try:
        if auth_service.current_user["IsAdmin"]:
            admin_menu()
        else:
            user_menu()
    finally:
        auth_service.logout()


def do_register():
    print("\n-- New account registration --")
    student_id = prompt_required("Student ID (letters/digits, 1-20 characters)", _new_student_id)
    name = prompt_required("Name", validator.validate_name)
    password = _prompt_new_password()
    tel = prompt_required("Contact (phone or e-mail)", validator.validate_tel)
    ok, message = user_service.register_user(student_id, name, password, tel)
    print(message)


def do_system_info():
    users = user_service.count_users()
    rows = db_manager.execute_query("SELECT COUNT(*) AS total FROM book")
    books = rows[0]["total"] if rows else 0
    print(f"  Application version : {settings.APP_VERSION}")
    print(f"  Database mode       : {db_mode_manager.mode or 'unknown'}")
    print(f"  Database file       : {db_manager.db_path}")
    print(f"  Connection status   : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"  Registered users    : {users}")
    print(f"  Books in catalogue  : {books}")
    print(f"  Log file            : {settings.FILE_PATHS['log_file']}")
    print(f"  Chart folder        : {settings.FILE_PATHS['charts_dir']}")
    print(f"  Backup folder       : {settings.FILE_PATHS['backup_dir']}")


def show_input_help():
    print("""
Input format instructions
  Student ID : 1-20 letters or digits, no spaces or special characters.
  Password   : 6-32 characters (stored as an MD5 hash).
  Name       : 1-20 characters (Chinese or English letters, spaces, . ' -).
  Contact    : 1-30 characters, phone number or e-mail address.
  Book ID    : 1-30 letters, digits or hyphens (ISBN style recommended), unique.
  Title      : 1-30 characters.   Author : 1-20 characters.
  Category   : 1-10 characters.   Publisher : 1-30 characters.
  Date       : YYYY-MM-DD (must be a real calendar date).
  Quantity   : whole number, 0 or greater.
  File paths : absolute or relative path to a .json or .csv file.
""")


def show_function_help():
    print("""
Function descriptions
  Regular users : borrow, return, reserve (queue when out of stock), cancel a
                  reservation, view personal records, search books, check book status.
  Administrators: user management, book management (add/update/delete/search),
                  circulation management (active loans, overdue, user records),
                  system statistics with charts, data import/export and backup,
                  system log viewer. Administrators also get all regular user functions.
  Limits        : regular users may hold 5 books at once, administrators 10.
                  Loan period is 30 days.
""")


def show_shortcut_help():
    print("""
Shortcut keys
  Type the number OR the letter shown in brackets to choose an option.
  0  Go back to the previous menu (or log out / exit at the top level).
  h  Show this shortcut help.
  ?  Help information (from the main menu).
  !  Cancel the current input or action at any prompt.
  Enter on an optional prompt skips the field.
""")


def help_menu():
    run_menu("Help", [
        (1, "i", "Input format instructions", show_input_help),
        (2, "f", "Function descriptions", show_function_help),
        (3, "k", "Shortcut key prompts", show_shortcut_help),
    ], back_label="Back")


def do_exit():
    print("Exiting the Library Management System. Goodbye!")
    raise ExitApplication()


def run_app():
    run_menu("Library Management System - Main Menu", [
        (1, "l", "User login", do_login),
        (2, "r", "User registration", do_register),
        (3, "i", "System information", do_system_info),
        (4, "?", "Help information", help_menu),
        (5, "x", "Exit system", do_exit),
    ], back_label="Exit system")


# ---------------------------------------------------------------- regular user

def user_menu():
    run_menu("Regular User Menu", [
        (1, "b", "Borrow a book", do_borrow),
        (2, "t", "Return a book", do_return),
        (3, "v", "Reserve an out-of-stock book", do_reserve),
        (4, "c", "Cancel a reservation", do_cancel_reservation),
        (5, "m", "My borrowing records", do_my_records),
        (6, "s", "Search books", search_books_menu),
        (7, "k", "Book status", do_book_status),
    ], back_label="Logout")


def _current_student_id():
    return auth_service.current_user["StudentId"]


def do_borrow():
    book_id = prompt_required("Book ID", validator.validate_book_id)
    _, message = borrow_service.borrow_book(_current_student_id(), book_id)
    print(message)


def do_return():
    book_id = prompt_required("Book ID", validator.validate_book_id)
    _, message = borrow_service.return_book(_current_student_id(), book_id)
    print(message)


def do_reserve():
    book_id = prompt_required("Book ID", validator.validate_book_id)
    _, message = borrow_service.reserve_book(_current_student_id(), book_id)
    print(message)


def do_cancel_reservation():
    book_id = prompt_required("Book ID", validator.validate_book_id)
    _, message = borrow_service.cancel_reservation(_current_student_id(), book_id)
    print(message)


def show_user_records(student_id):
    records = borrow_service.get_user_records(student_id)
    print("\n  -- Currently borrowed --")
    print_table(records["borrowed"], [
        ("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
        ("DueDate", "Due date"), ("Status", "Status")])
    print("\n  -- Reservations in queue --")
    print_table(records["reserved"], [
        ("BookId", "Book ID"), ("BookName", "Title"), ("QueueNumber", "Queue #")])
    print("\n  -- Past records (returned) --")
    print_table(records["history"], [
        ("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
        ("ReturnTime", "Returned")])


def do_my_records():
    show_user_records(_current_student_id())


def search_books_menu():
    run_menu("Search Books", [
        (1, "t", "Title (fuzzy match)", lambda: _search("title")),
        (2, "a", "Author (exact match)", lambda: _search("author")),
        (3, "c", "Category (filter)", lambda: _search("category")),
        (4, "i", "Book ID (exact match)", lambda: _search("book_id")),
        (5, "p", "Publisher (exact match)", lambda: _search("publisher")),
    ], back_label="Back")


_SEARCH_LABELS = {
    "title": "Title keyword",
    "author": "Author name",
    "category": "Category",
    "book_id": "Book ID",
    "publisher": "Publisher",
}


def _search(kind):
    keyword = prompt_required(_SEARCH_LABELS[kind], validator.validate_search_keyword)
    search = {
        "title": book_service.search_by_title,
        "author": book_service.search_by_author,
        "category": book_service.search_by_category,
        "book_id": book_service.search_by_book_id,
        "publisher": book_service.search_by_publisher,
    }[kind]
    rows = search(keyword)
    print(f"  Found {len(rows)} book(s).")
    print_table(rows, BOOK_COLUMNS)


def show_book_status(book_id):
    status = borrow_service.get_book_status(book_id)
    if status is None:
        print("  Book not found.")
        return
    book = status["book"]
    print(f"\n  Book ID   : {book['BookId']}")
    print(f"  Title     : {book['BookName']}")
    print(f"  Author    : {book['Auth']}")
    print(f"  Category  : {book['Category'] or '-'}")
    print(f"  Publisher : {book['Publisher'] or '-'}")
    print(f"  Published : {book['PublishTime'] or '-'}")
    print(f"  Stock     : {book['NumStorage']} total, {book['NumCanBorrow']} available, "
          f"{book['NumBookinged']} reserved")
    print("\n  -- Current borrowers --")
    print_table(status["borrowers"], [
        ("StudentId", "Student ID"), ("Name", "Name"), ("BorrowTime", "Borrowed")])
    print("\n  -- Reservation queue --")
    print_table(status["queue"], [
        ("QueueNumber", "Queue #"), ("StudentId", "Student ID"), ("Name", "Name")])


def do_book_status():
    book_id = prompt_required("Book ID", validator.validate_book_id)
    show_book_status(book_id)


# ---------------------------------------------------------------- administrator

def admin_menu():
    run_menu("Administrator Menu", [
        (1, "u", "User management", user_management_menu),
        (2, "k", "Book management", book_management_menu),
        (3, "c", "Circulation management", circulation_menu),
        (4, "s", "System statistics and charts", do_statistics),
        (5, "d", "Data import/export and backup", data_menu),
        (6, "f", "Regular user functions", user_menu),
        (7, "g", "View system log", do_view_log),
    ], back_label="Logout")


@admin_only
def user_management_menu():
    run_menu("User Management", [
        (1, "l", "List all users", do_list_users),
        (2, "a", "Register new user", do_admin_register_user),
        (3, "e", "Update user information", do_update_user),
        (4, "d", "Delete user", do_delete_user),
        (5, "r", "Change user role", do_change_role),
    ], back_label="Back")


@admin_only
def do_list_users():
    users = _role_rows(user_service.get_all_users())
    print(f"  Total users: {len(users)}")
    print_table(users, USER_COLUMNS)


@admin_only
def do_admin_register_user():
    student_id = prompt_required("Student ID", _new_student_id)
    name = prompt_required("Name", validator.validate_name)
    password = _prompt_new_password()
    tel = prompt_required("Contact (phone or e-mail)", validator.validate_tel)
    is_admin = confirm("Grant administrator privileges?")
    ok, message = user_service.create_user(student_id, name, password, tel, is_admin)
    print(message)


@admin_only
def do_update_user():
    student_id = prompt_required("Student ID of the user to update", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("  User not found.")
        return
    print_table(_role_rows([user]), USER_COLUMNS)
    name = prompt_optional("New name", validator.validate_name)
    password = prompt_secret_optional("New password", validator.validate_password)
    tel = prompt_optional("New contact", validator.validate_tel)
    if name is None and password is None and tel is None:
        print("  No changes entered.")
        return
    ok, message = user_service.update_user(student_id, name=name, password=password, tel=tel)
    print(message)


@admin_only
def do_delete_user():
    student_id = prompt_required("Student ID of the user to delete", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("  User not found.")
        return
    if not confirm(f"Delete user {student_id} ({user['Name']})? This cannot be undone"):
        print("  Deletion cancelled.")
        return
    ok, message = user_service.delete_user(student_id)
    print(message)


@admin_only
def do_change_role():
    student_id = prompt_required("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("  User not found.")
        return
    current = "Administrator" if user["IsAdmin"] else "Regular user"
    print(f"  Current role of {student_id}: {current}")
    make_admin = confirm("Set this user's role to Administrator? (No = Regular user)")
    ok, message = user_service.set_user_role(student_id, make_admin)
    print(message)


@admin_only
def book_management_menu():
    run_menu("Book Management", [
        (1, "l", "List all books", do_list_books),
        (2, "a", "Add new book", do_add_book),
        (3, "e", "Update book information", do_update_book),
        (4, "d", "Delete book", do_delete_book),
        (5, "s", "Search books", search_books_menu),
        (6, "k", "Book status", do_book_status),
    ], back_label="Back")


@admin_only
def do_list_books():
    books = book_service.get_all_books()
    print(f"  Total books: {len(books)}")
    print_table(books, BOOK_COLUMNS)


@admin_only
def do_add_book():
    print("  Enter the book details (type ! at any prompt to cancel).")
    title = prompt_required("Title", validator.validate_book_title)
    book_id = prompt_required("Book ID (unique)", _new_book_id)
    author = prompt_required("Author", validator.validate_author)
    category = prompt_optional("Category", validator.validate_category)
    publisher = prompt_optional("Publisher", validator.validate_publisher)
    publish_time = prompt_optional("Publication date (YYYY-MM-DD)", validator.validate_date)
    stock = prompt_required("Stock quantity", validator.validate_quantity)
    ok, message = book_service.add_book(title, book_id, author, category, publisher,
                                        publish_time, stock)
    print(message)


@admin_only
def do_update_book():
    book_id = prompt_required("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  Book not found.")
        return
    print_table([book], BOOK_COLUMNS)
    changes = {}
    title = prompt_optional("New title", validator.validate_book_title)
    if title is not None:
        changes["book_name"] = title
    author = prompt_optional("New author", validator.validate_author)
    if author is not None:
        changes["auth"] = author
    category = prompt_optional("New category", validator.validate_category)
    if category is not None:
        changes["category"] = category
    publisher = prompt_optional("New publisher", validator.validate_publisher)
    if publisher is not None:
        changes["publisher"] = publisher
    publish_time = prompt_optional("New publication date (YYYY-MM-DD)", validator.validate_date)
    if publish_time is not None:
        changes["publish_time"] = publish_time
    stock = prompt_optional("New total stock quantity", validator.validate_quantity)
    if stock is not None:
        changes["num_storage"] = stock
    if not changes:
        print("  No changes entered.")
        return
    ok, message = book_service.update_book(book_id, **changes)
    print(message)


@admin_only
def do_delete_book():
    book_id = prompt_required("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  Book not found.")
        return
    if not confirm(f"Delete book '{book['BookName']}' ({book_id})? This cannot be undone"):
        print("  Deletion cancelled.")
        return
    ok, message = book_service.delete_book(book_id)
    print(message)


@admin_only
def circulation_menu():
    run_menu("Circulation Management", [
        (1, "l", "List active loans and reservations", do_list_active_loans),
        (2, "o", "List overdue loans", do_list_overdue),
        (3, "r", "View a user's borrowing records", do_user_records_admin),
    ], back_label="Back")


def _active_rows(rows):
    return [dict(row, State=("Borrowed" if row["BorrowState"] == 1 else f"Queue #{row['BookingState']}"))
            for row in rows]


@admin_only
def do_list_active_loans():
    rows = _active_rows(borrow_service.get_all_active_loans())
    print(f"  Active loans and reservations: {len(rows)}")
    print_table(rows, [
        ("StudentId", "Student ID"), ("Name", "Name"), ("BookId", "Book ID"),
        ("BookName", "Title"), ("BorrowTime", "Since"), ("State", "State")])


@admin_only
def do_list_overdue():
    rows = [row for row in borrow_service.get_all_active_loans()
            if row["BorrowState"] == 1 and is_overdue(row["BorrowTime"])]
    rows = [dict(row, DueDate=due_date_for(row["BorrowTime"])) for row in rows]
    print(f"  Overdue loans: {len(rows)}")
    print_table(rows, [
        ("StudentId", "Student ID"), ("Name", "Name"), ("BookId", "Book ID"),
        ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("DueDate", "Was due")])


@admin_only
def do_user_records_admin():
    student_id = prompt_required("Student ID", validator.validate_student_id)
    if user_service.get_user_by_id(student_id) is None:
        print("  User not found.")
        return
    show_user_records(student_id)


@admin_only
def do_statistics():
    summary = stats_service.get_summary()
    print("\n  -- Overview --")
    print(f"  Total books            : {summary['total_books']}")
    print(f"  Total users            : {summary['total_users']}")
    print(f"  Current loans          : {summary['active_loans']}")
    print(f"  Current reservations   : {summary['active_reservations']}")
    print(f"  Copies on shelf / total: {summary['available_copies']} / {summary['total_copies']}")
    print(f"\n  -- Books with insufficient stock (fewer than {settings.LOW_STOCK_THRESHOLD}) --")
    print_table(summary["low_stock"], [("book_id", "Book ID"), ("title", "Title"), ("stock", "Stock")])
    print("\n  -- Circulation frequency --")
    print_table(summary["circulation_ranking"], [
        ("book_id", "Book ID"), ("title", "Title"), ("count", "Times circulated")])
    paths = stats_service.generate_charts(summary)
    if paths:
        print("\n  Charts saved:")
        for path in paths:
            print(f"    {path}")
    else:
        print("\n  No charts were generated (not enough data or a chart error occurred).")


@admin_only
def data_menu():
    run_menu("Data Import/Export and Backup", [
        (1, "u", "Export user data (CSV)", do_export_users),
        (2, "b", "Export book data (JSON)", do_export_books),
        (3, "i", "Import user data (JSON/CSV)", do_import_users),
        (4, "m", "Import book data (JSON/CSV)", do_import_books),
        (5, "k", "Create backup now", do_backup_now),
        (6, "r", "Restore from backup", do_restore),
    ], back_label="Back")


@admin_only
def do_export_users():
    path = prompt_optional("Output file path", validator.validate_file_path)
    result = export_users_csv(path)
    print(f"  Users exported to: {result}" if result else "  Export failed. See the log for details.")


@admin_only
def do_export_books():
    path = prompt_optional("Output file path", validator.validate_file_path)
    result = export_books_json(path)
    print(f"  Books exported to: {result}" if result else "  Export failed. See the log for details.")


@admin_only
def do_import_users():
    path = prompt_required("Path to a .json or .csv user file", validator.validate_file_path)
    _, message = import_users(path)
    print(f"  {message}")


@admin_only
def do_import_books():
    path = prompt_required("Path to a .json or .csv book file", validator.validate_file_path)
    _, message = import_books(path)
    print(f"  {message}")


@admin_only
def do_backup_now():
    result = create_backup()
    print(f"  Backup created: {result}" if result else "  Backup failed. See the log for details.")


@admin_only
def do_restore():
    backups = list_backups()
    if not backups:
        print("  No backup files found in the backup folder.")
        return
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {path}")
    answer = prompt_required("Enter a backup number or full file path", validator.validate_file_path)
    if answer.isdigit() and 1 <= int(answer) <= len(backups):
        path = backups[int(answer) - 1]
    else:
        path = answer
    if not confirm("Restoring overwrites the current data. Continue"):
        print("  Restore cancelled.")
        return
    if restore_backup(path):
        print("  Restore completed successfully.")
    else:
        print("  Restore failed. The current data was not changed. See the log for details.")


@admin_only
def do_view_log():
    lines = read_recent_logs(30)
    if lines is None:
        print("  Could not read the log file.")
    elif not lines:
        print("  The log is empty.")
    else:
        for line in lines:
            print("  " + line)
