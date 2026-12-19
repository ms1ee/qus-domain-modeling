"""Multi-level command-line menus for administrators and regular users."""
import os
from dataclasses import asdict

from cli.ui import (
    BackRequested,
    ExitProgram,
    ask,
    ask_password,
    ask_valid,
    confirm,
    pause,
    print_banner,
    print_pairs,
    print_result,
    print_table,
    read_line,
)
from config.database_mode import db_mode_manager
from config.settings import (
    APP_NAME,
    APP_VERSION,
    FILE_PATHS,
    LOAN_PERIOD_DAYS,
    MAX_BORROW_LIMIT,
)
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_service import data_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager
from utils.logger import log_error
from utils.validators import validator

LOGOUT = "logout"

BOOK_COLUMNS = [
    ("book_id", "Book ID"), ("book_name", "Title"), ("auth", "Author"),
    ("category", "Category"), ("publisher", "Publisher"), ("publish_time", "Published"),
    ("num_storage", "Stock"), ("num_can_borrow", "Available"), ("num_booked", "Reserved"),
]
USER_COLUMNS = [
    ("student_id", "Student ID"), ("name", "Name"), ("role", "Role"),
    ("tel", "Contact"), ("create_time", "Created"),
]
HISTORY_COLUMNS = [
    ("book_id", "Book ID"), ("book_name", "Title"), ("borrow_time", "Borrow Date"),
    ("due_date", "Due Date"), ("return_time", "Return Date"), ("status", "Status"),
]
RESERVATION_COLUMNS = [
    ("book_id", "Book ID"), ("book_name", "Title"), ("queue", "Queue No."),
    ("borrow_time", "Reserved On"), ("status", "Status"),
]
LOAN_COLUMNS = [
    ("student_id", "Student ID"), ("student_name", "Name"), ("book_id", "Book ID"),
    ("book_name", "Title"), ("borrow_time", "Borrow Date"), ("due_date", "Due Date"),
    ("status", "Status"),
]


# ---------------------------------------------------------------- helpers

def _book_rows(books):
    return [asdict(book) for book in books]


def _user_rows(users):
    return [
        {"student_id": u.student_id, "name": u.name, "role": "Admin" if u.is_admin else "User",
         "tel": u.tel, "create_time": u.create_time}
        for u in users
    ]


def _current_student_id():
    return auth_service.current_user.student_id


def run_handler(handler):
    """Run a menu action; keeps the program alive on errors."""
    try:
        return handler()
    except ExitProgram:
        raise
    except BackRequested:
        print("  Operation cancelled.")
    except DatabaseError as exc:
        log_error("menu", str(exc))
        print(f"  [ERROR] Database problem: {exc}")
    except Exception as exc:  # noqa: BLE001 - keep the system running
        log_error("menu", f"unexpected {type(exc).__name__}: {exc}")
        print("  [ERROR] An unexpected error occurred. The operation was cancelled.")
    return None


def run_menu(title, options, top_level=False):
    """Show a menu until the user goes back. options: (key, shortcut, label, handler)."""
    while True:
        print_banner(title)
        for key, shortcut, label, _ in options:
            print(f"  [{key}] {label}  (shortcut: {shortcut})")
        print("  [?] Help   [b] Back   [q] Quit")
        choice = read_line("Select an option: ").strip().lower()
        if choice == "q":
            raise ExitProgram()
        if choice == "?":
            show_help_menu()
            continue
        if choice == "b":
            if top_level:
                print("  This is the main menu. Choose option 0 (or 'x') to exit.")
                continue
            return None
        selected = None
        for option in options:
            if choice in (option[0], option[1]):
                selected = option
                break
        if selected is None:
            print("  Invalid option. Enter a number, a shortcut key, '?' for help or 'b' to go back.")
            continue
        result = run_handler(selected[3])
        if result == LOGOUT:
            return LOGOUT


# ---------------------------------------------------------------- help

def show_input_formats():
    print_banner("Input Format Instructions")
    print("""  Student ID : 1-20 letters or digits only (no spaces or special characters).
  Name       : 1-20 characters (Chinese or English).
  Password   : required, up to 64 characters (stored as an MD5 hash).
  Contact    : optional, up to 30 characters (phone number or e-mail).
  Book ID    : 1-30 characters: letters, digits or hyphens (ISBN recommended).
  Title      : 1-30 characters.      Author : 1-20 characters.
  Category   : optional, up to 10 characters.
  Publisher  : optional, up to 30 characters.
  Date       : YYYY-MM-DD, e.g. 2024-05-01.
  Stock      : non-negative whole number.
  Import     : .json (a list of records) or .csv (header row, same field names).
               Imported users need a 'password' field.""")
    pause()


def show_function_descriptions():
    print_banner("Function Descriptions")
    print(f"""  Regular users can:
    - Borrow a book (max {MAX_BORROW_LIMIT} at a time, loan period {LOAN_PERIOD_DAYS} days).
    - Return a borrowed book (the next reservation in the queue is notified).
    - Reserve a book that has no copies available, and cancel a reservation.
    - Search books (by title, author, category, book ID, publisher), view book status,
      and review personal circulation history.
  Administrators can additionally:
    - Manage users (add, view, update, delete, change role).
    - Manage books (add, update, delete, list, search, status).
    - Manage circulation on behalf of students and list active loans.
    - View system statistics and generate matplotlib charts (PNG in data/charts).
    - Import/export data (users CSV, books JSON), back up and restore the database.""")
    pause()


def show_shortcut_keys():
    print_banner("Shortcut Keys")
    print("""  Numbers or letter shortcuts select menu items (e.g. '1' or 'o').
  ?  Show help at any menu.
  b  Go back to the previous menu or cancel the current input.
  q  Quit the program immediately.
  Confirmation prompts accept 'y' (yes) or anything else (no).""")
    pause()


def help_options():
    return [
        ("1", "f", "Input format instructions", show_input_formats),
        ("2", "d", "Function descriptions", show_function_descriptions),
        ("3", "k", "Shortcut key prompts", show_shortcut_keys),
    ]


def show_help_menu():
    run_menu("Help Center", help_options())


# ---------------------------------------------------------------- session

def login_flow():
    print_banner("User Login")
    student_id = ask_valid("Student ID", validator.validate_student_id)
    password = ask_password("Password", validator.validate_password)
    ok, message = auth_service.login(student_id, password)
    print(f"  {message}")
    if not ok:
        pause()
        return None
    try:
        if auth_service.is_admin():
            run_menu(f"Administrator Menu - {auth_service.current_user.name}", admin_options())
        else:
            user_session_menu()
    finally:
        auth_service.logout()
    print("  You have been logged out.")
    return None


def register_flow():
    print_banner("User Registration")
    student_id = ask_valid("Student ID", validator.validate_student_id)
    name = ask_valid("Name (1-20 characters)", validator.validate_name)
    while True:
        password = ask_password("Password", validator.validate_password)
        confirmation = ask_password("Confirm password", validator.validate_password)
        if password == confirmation:
            break
        print("  Passwords do not match. Please try again.")
    tel = ask_valid("Contact (phone/e-mail, Enter to skip)", validator.validate_tel, allow_empty=True)
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    print_result(ok, message)
    return None


def show_system_info():
    print_banner("System Information")
    connected = db_manager.test_connection()
    summary = stats_service.get_summary()
    print_pairs([
        ("Application", f"{APP_NAME} v{APP_VERSION}"),
        ("Database mode", db_mode_manager.current_mode or "not selected"),
        ("Database file", db_manager.db_path),
        ("Database status", "Connected" if connected else "NOT CONNECTED"),
        ("Total books", summary["total_books"] if summary else "unavailable"),
        ("Total users", summary["total_users"] if summary else "unavailable"),
        ("Log file", FILE_PATHS["log_file"]),
        ("Chart directory", FILE_PATHS["charts_dir"]),
        ("Backup directory", FILE_PATHS["backup_dir"]),
        ("Loan period", f"{LOAN_PERIOD_DAYS} days"),
        ("Borrow limit", f"{MAX_BORROW_LIMIT} books per user"),
    ])
    pause()
    return None


def exit_system():
    if confirm("Exit the system now?"):
        raise ExitProgram()
    return None


def main_options():
    return [
        ("1", "l", "User login", login_flow),
        ("2", "r", "User registration", register_flow),
        ("3", "i", "System information", show_system_info),
        ("4", "h", "Help information", show_help_menu),
        ("0", "x", "Exit system", exit_system),
    ]


def run_main_menu():
    run_menu(f"{APP_NAME} - Main Menu", main_options(), top_level=True)


# ---------------------------------------------------------------- regular user functions

def user_options():
    return [
        ("1", "o", "Borrow a book", borrow_action),
        ("2", "t", "Return a book", return_action),
        ("3", "v", "Reservations (reserve / cancel)", reservation_menu),
        ("4", "s", "Query books and my records", query_menu),
        ("0", "x", "Logout", lambda: LOGOUT),
    ]


def user_session_menu():
    name = auth_service.current_user.name
    return run_menu(f"User Menu - {name}", user_options())


def borrow_action():
    book_id = ask_valid("Book ID", validator.validate_book_id)
    ok, message = borrow_service.borrow_book(_current_student_id(), book_id)
    print_result(ok, message)


def return_action():
    book_id = ask_valid("Book ID", validator.validate_book_id)
    ok, message = borrow_service.return_book(_current_student_id(), book_id)
    print_result(ok, message)


def reserve_action():
    book_id = ask_valid("Book ID", validator.validate_book_id)
    ok, message = borrow_service.reserve_book(_current_student_id(), book_id)
    print_result(ok, message)


def cancel_reservation_action():
    book_id = ask_valid("Book ID", validator.validate_book_id)
    ok, message = borrow_service.cancel_reservation(_current_student_id(), book_id)
    print_result(ok, message)


def reservation_menu():
    run_menu("Reservations", [
        ("1", "n", "Reserve a book", reserve_action),
        ("2", "c", "Cancel my reservation", cancel_reservation_action),
    ])


def query_menu():
    run_menu("Query", [
        ("1", "f", "Search books", search_menu),
        ("2", "d", "Book status and circulation", book_status_action),
        ("3", "m", "My circulation history", my_history_action),
    ])


def _search_and_show(prompt, finder):
    keyword = ask(prompt)
    if not keyword:
        print("  The search keyword cannot be empty.")
        return
    books = finder(keyword)
    print(f"  Found {len(books)} book(s).")
    print_table(_book_rows(books), BOOK_COLUMNS)


def _search_book_id(keyword):
    book = book_service.search_by_book_id(keyword)
    return [book] if book else []


def search_menu():
    run_menu("Search Books", [
        ("1", "t", "Fuzzy search by title", lambda: _search_and_show("Title keyword", book_service.search_by_title)),
        ("2", "a", "Exact search by author", lambda: _search_and_show("Author name", book_service.search_by_author)),
        ("3", "c", "Filter by category", lambda: _search_and_show("Category", book_service.search_by_category)),
        ("4", "i", "Exact search by book ID", lambda: _search_and_show("Book ID", _search_book_id)),
        ("5", "p", "Search by publisher", lambda: _search_and_show("Publisher", book_service.search_by_publisher)),
    ])


def book_status_action():
    book_id = ask_valid("Book ID", validator.validate_book_id)
    status = book_service.get_book_status(book_id)
    if status is None:
        print_result(False, f"Book '{book_id}' not found.")
        return
    book = status["book"]
    print_pairs([
        ("Title", book.book_name), ("Book ID", book.book_id), ("Author", book.auth),
        ("Category", book.category or "-"), ("Publisher", book.publisher or "-"),
        ("Publish date", book.publish_time or "-"), ("Total stock", book.num_storage),
        ("Available", book.num_can_borrow), ("Reserved", book.num_booked),
    ])
    print("\n  Active loans:")
    print_table(status["active_loans"], [("student_id", "Student ID"), ("student_name", "Name"),
                                         ("borrow_time", "Borrow Date")])
    print("\n  Reservation queue:")
    print_table(status["reservations"], [("queue", "Queue No."), ("student_id", "Student ID"),
                                         ("student_name", "Name"), ("reserved_on", "Reserved On")])
    pause()


def my_history_action():
    data = borrow_service.get_user_circulation(_current_student_id())
    if data is None:
        print_result(False, "Could not load your circulation records.")
        return
    print("\n  Currently borrowed:")
    print_table(data["borrowed"], HISTORY_COLUMNS)
    print("\n  Reservations:")
    print_table(data["reservations"], RESERVATION_COLUMNS)
    print("\n  Past records:")
    print_table(data["history"], HISTORY_COLUMNS)
    pause()


# ---------------------------------------------------------------- administrator

def admin_options():
    return [
        ("1", "u", "User management", user_management_menu),
        ("2", "k", "Book management", book_management_menu),
        ("3", "c", "Circulation management", circulation_menu),
        ("4", "g", "System statistics", statistics_menu),
        ("5", "d", "Data import/export and backup", data_menu),
        ("6", "r", "Regular user functions", user_session_menu),
        ("0", "x", "Logout", lambda: LOGOUT),
    ]


def user_management_menu():
    run_menu("User Management", [
        ("1", "l", "List all users", list_users_action),
        ("2", "a", "Add user", register_flow),
        ("3", "v", "View user details", view_user_action),
        ("4", "e", "Update user", update_user_action),
        ("5", "d", "Delete user", delete_user_action),
        ("6", "r", "Change user role", change_role_action),
    ])


def list_users_action():
    users = user_service.get_all_users()
    print(f"  Total users: {len(users)}")
    print_table(_user_rows(users), USER_COLUMNS)
    pause()


def view_user_action():
    student_id = ask_valid("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_result(False, f"User '{student_id}' not found.")
        return
    print_pairs([
        ("Student ID", user.student_id), ("Name", user.name),
        ("Role", "Administrator" if user.is_admin else "Regular user"),
        ("Contact", user.tel or "-"), ("Created", user.create_time or "-"),
        ("Updated", user.update_time or "-"),
    ])
    pause()


def update_user_action():
    student_id = ask_valid("Student ID to update", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_result(False, f"User '{student_id}' not found.")
        return
    print(f"  Current: name={user.name}, contact={user.tel or '-'}. Press Enter to keep a value.")
    name = ask_valid("New name", validator.validate_name, allow_empty=True)
    tel = ask_valid("New contact", validator.validate_tel, allow_empty=True)
    password = None
    if confirm("Change the password?"):
        password = ask_password("New password", validator.validate_password)
    ok, message = user_service.update_user(student_id, name=name or None, password=password, tel=tel or None)
    print_result(ok, message)


def delete_user_action():
    student_id = ask_valid("Student ID to delete", validator.validate_student_id)
    if student_id == _current_student_id():
        print_result(False, "You cannot delete the account you are logged in with.")
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_result(False, f"User '{student_id}' not found.")
        return
    if not confirm(f"Delete user '{user.name}' ({student_id}) and all of their circulation records?"):
        print("  Deletion cancelled.")
        return
    ok, message = user_service.delete_user(student_id)
    print_result(ok, message)


def change_role_action():
    student_id = ask_valid("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_result(False, f"User '{student_id}' not found.")
        return
    print(f"  Current role: {'Administrator' if user.is_admin else 'Regular user'}")
    make_admin = confirm("Grant administrator privileges? (answer n to make a regular user)")
    ok, message = user_service.set_user_role(student_id, make_admin)
    print_result(ok, message)


def book_management_menu():
    run_menu("Book Management", [
        ("1", "l", "List all books", list_books_action),
        ("2", "a", "Add book", add_book_action),
        ("3", "e", "Update book", update_book_action),
        ("4", "d", "Delete book", delete_book_action),
        ("5", "s", "Search books", search_menu),
        ("6", "v", "View book status", book_status_action),
    ])


def list_books_action():
    books = book_service.get_all_books()
    print(f"  Total books: {len(books)}")
    print_table(_book_rows(books), BOOK_COLUMNS)
    pause()


def add_book_action():
    print_banner("Add Book")
    title = ask_valid("Book title (1-30 characters)", validator.validate_book_name)
    book_id = ask_valid("Book ID (ISBN recommended)", validator.validate_book_id)
    author = ask_valid("Author (1-20 characters)", validator.validate_author)
    category = ask_valid("Category (optional)", validator.validate_category, allow_empty=True)
    publisher = ask_valid("Publisher (optional)", validator.validate_publisher, allow_empty=True)
    publish_date = ask_valid("Publication date YYYY-MM-DD (optional)",
                             validator.validate_optional_date, allow_empty=True)
    stock = ask_valid("Stock quantity (non-negative integer)", validator.validate_stock)
    ok, message = book_service.add_book(
        title, book_id, author, category or None, publisher or None, publish_date or None, int(stock)
    )
    print_result(ok, message)


def update_book_action():
    book_id = ask_valid("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_result(False, f"Book '{book_id}' not found.")
        return
    print(f"  Current: stock={book.num_storage}, available={book.num_can_borrow}, reserved={book.num_booked}")
    print("  Press Enter to keep the current value.")
    fields = [
        ("book_name", "Title", validator.validate_book_name, book.book_name),
        ("auth", "Author", validator.validate_author, book.auth),
        ("category", "Category", validator.validate_category, book.category or ""),
        ("publisher", "Publisher", validator.validate_publisher, book.publisher or ""),
        ("publish_time", "Publication date", validator.validate_optional_date, book.publish_time or ""),
        ("num_storage", "Stock quantity", validator.validate_stock, str(book.num_storage)),
    ]
    changes = {}
    for key, label, validate, current in fields:
        value = ask_valid(f"{label} [{current}]", validate, allow_empty=True)
        if value and value != current:
            changes[key] = value
    if not changes:
        print_result(False, "No changes were entered.")
        return
    ok, message = book_service.update_book(book_id, **changes)
    print_result(ok, message)


def delete_book_action():
    book_id = ask_valid("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_result(False, f"Book '{book_id}' not found.")
        return
    if not confirm(f"Delete '{book.book_name}' ({book_id})? Its circulation history will be removed too."):
        print("  Deletion cancelled.")
        return
    ok, message = book_service.delete_book(book_id)
    print_result(ok, message)


def circulation_menu():
    run_menu("Circulation Management", [
        ("1", "o", "Borrow on behalf of a student", admin_borrow_action),
        ("2", "t", "Return on behalf of a student", admin_return_action),
        ("3", "v", "Reserve on behalf of a student", admin_reserve_action),
        ("4", "l", "List all active loans", list_active_loans_action),
    ])


def _ask_student_and_book():
    student_id = ask_valid("Student ID", validator.validate_student_id)
    book_id = ask_valid("Book ID", validator.validate_book_id)
    return student_id, book_id


def admin_borrow_action():
    student_id, book_id = _ask_student_and_book()
    ok, message = borrow_service.borrow_book(student_id, book_id)
    print_result(ok, message)


def admin_return_action():
    student_id, book_id = _ask_student_and_book()
    ok, message = borrow_service.return_book(student_id, book_id)
    print_result(ok, message)


def admin_reserve_action():
    student_id, book_id = _ask_student_and_book()
    ok, message = borrow_service.reserve_book(student_id, book_id)
    print_result(ok, message)


def list_active_loans_action():
    loans = borrow_service.get_all_active_loans()
    print(f"  Active loans: {len(loans)}")
    print_table(loans, LOAN_COLUMNS)
    pause()


def statistics_menu():
    run_menu("System Statistics", [
        ("1", "s", "Statistics summary", show_summary_action),
        ("2", "c", "Generate statistical charts", generate_charts_action),
    ])


def show_summary_action():
    summary = stats_service.get_summary()
    if summary is None:
        print_result(False, "Statistics are unavailable because of a database problem.")
        return
    print_pairs([
        ("Total books", summary["total_books"]),
        ("Total users", summary["total_users"]),
        ("Current loans", summary["active_loans"]),
        ("Current reservations", summary["active_reservations"]),
    ])
    print("\n  Books with insufficient stock (fewer than 3 copies):")
    print_table(summary["low_stock"], [("book_id", "Book ID"), ("book_name", "Title"), ("stock", "Stock")])
    print("\n  Circulation frequency (most borrowed first):")
    print_table(summary["frequency"], [("book_id", "Book ID"), ("book_name", "Title"),
                                       ("times", "Times borrowed")])
    pause()


def generate_charts_action():
    if not chart_generator.available:
        print_result(False, "matplotlib is not installed; charts cannot be generated.")
        return
    paths = chart_generator.generate_circulation_charts()
    if not paths:
        print_result(False, "No charts were generated (no data or a rendering problem).")
        return
    print("  Charts saved:")
    for path in paths:
        print(f"    {path}")


def data_menu():
    run_menu("Data Import/Export and Backup", [
        ("1", "u", "Export users to CSV", export_users_action),
        ("2", "o", "Export books to JSON", export_books_action),
        ("3", "i", "Import users (JSON/CSV)", import_users_action),
        ("4", "m", "Import books (JSON/CSV)", import_books_action),
        ("5", "b", "Back up database now", backup_now_action),
        ("6", "l", "List backups", list_backups_action),
        ("7", "r", "Restore database from backup", restore_backup_action),
    ])


def export_users_action():
    path = data_service.export_users_csv()
    if path:
        print_result(True, f"Users exported to {path}")
    else:
        print_result(False, "User export failed. Check folder permissions and the log.")


def export_books_action():
    path = data_service.export_books_json()
    if path:
        print_result(True, f"Books exported to {path}")
    else:
        print_result(False, "Book export failed. Check folder permissions and the log.")


def import_users_action():
    path = ask("Path to user file (.json or .csv)")
    ok, message = data_service.import_users(path)
    print_result(ok, message)


def import_books_action():
    path = ask("Path to book file (.json or .csv)")
    ok, message = data_service.import_books(path)
    print_result(ok, message)


def backup_now_action():
    path = backup_service.create_backup()
    if path:
        print_result(True, f"Backup saved to {path}")
    else:
        print_result(False, "Backup failed. See the log for details.")


def list_backups_action():
    backups = backup_service.list_backups()
    if not backups:
        print("  No backups found.")
        return
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {os.path.basename(path)}")


def restore_backup_action():
    backups = backup_service.list_backups()
    if not backups:
        print_result(False, "No backups are available to restore.")
        return
    list_backups_action()
    choice = ask("Enter the backup number to restore")
    if not choice.isdigit() or not 1 <= int(choice) <= len(backups):
        print_result(False, "Invalid backup number.")
        return
    if not confirm("Restore the database? Current data will be replaced (a safety backup is made first)."):
        print("  Restore cancelled.")
        return
    ok, message = backup_service.restore_backup(backups[int(choice) - 1])
    print_result(ok, message)
