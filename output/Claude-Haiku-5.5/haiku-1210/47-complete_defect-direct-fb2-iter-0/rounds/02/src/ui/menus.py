"""Multi-level command-line menus and interaction flows."""
import os

from config import settings
from config.database_mode import db_mode_manager
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_transfer_service import data_transfer_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui.console import (CancelInput, choose, confirm, pause, print_banner,
                        print_records, prompt, prompt_secret)
from utils.backup import backup_manager
from utils.chart_generator import chart_generator
from utils.database import db_manager
from utils.logger import log_error
from utils.validators import validator

MAIN_OPTIONS = [
    ("1", "l", "User login"),
    ("2", "r", "User registration"),
    ("3", "i", "System information"),
    ("4", "h", "Help"),
    ("0", "q", "Exit system"),
]
USER_OPTIONS = [
    ("1", "b", "Borrow a book"),
    ("2", "r", "Return a book"),
    ("3", "v", "Reserve a book / cancel reservation"),
    ("4", "q", "Query my circulation records"),
    ("5", "s", "Search books"),
    ("6", "d", "Book status details"),
    ("0", "x", "Back / logout"),
]
ADMIN_OPTIONS = [
    ("1", "u", "User management"),
    ("2", "k", "Book management"),
    ("3", "c", "Circulation management"),
    ("4", "t", "System statistics"),
    ("5", "d", "Data import/export and backup"),
    ("6", "r", "Regular user functions"),
    ("0", "x", "Back / logout"),
]
USER_MGMT_OPTIONS = [
    ("1", "l", "List all users"),
    ("2", "v", "View user details"),
    ("3", "n", "Register a new user"),
    ("4", "e", "Update user information"),
    ("5", "p", "Change user permission (role)"),
    ("6", "d", "Delete user"),
    ("0", "x", "Back"),
]
BOOK_MGMT_OPTIONS = [
    ("1", "a", "Add a book"),
    ("2", "s", "Search books"),
    ("3", "v", "View book status and circulation"),
    ("4", "e", "Update book information"),
    ("5", "d", "Delete book"),
    ("6", "l", "List all books"),
    ("0", "x", "Back"),
]
CIRC_OPTIONS = [
    ("1", "b", "Borrow a book for a user"),
    ("2", "r", "Return a book for a user"),
    ("3", "v", "Reserve a book for a user / cancel"),
    ("4", "h", "View a user's circulation history"),
    ("5", "o", "List all active loans"),
    ("0", "x", "Back"),
]
STATS_OPTIONS = [
    ("1", "s", "System summary"),
    ("2", "l", "Low stock books"),
    ("3", "f", "Circulation frequency"),
    ("4", "c", "Generate statistical charts (PNG)"),
    ("5", "k", "Clean up old chart files"),
    ("0", "x", "Back"),
]
DATA_OPTIONS = [
    ("1", "u", "Export user data (CSV)"),
    ("2", "b", "Export book data (JSON)"),
    ("3", "i", "Import users (JSON or CSV)"),
    ("4", "m", "Import books (JSON or CSV)"),
    ("5", "n", "Create a backup now"),
    ("6", "r", "Restore from a backup"),
    ("7", "g", "View recent system log entries"),
    ("0", "x", "Back"),
]
HELP_OPTIONS = [
    ("1", "i", "Input format instructions"),
    ("2", "f", "Function descriptions"),
    ("3", "s", "Shortcut key prompts"),
    ("0", "x", "Back to previous menu"),
]
SEARCH_OPTIONS = [
    ("1", "t", "By title (fuzzy match)"),
    ("2", "a", "By author (exact)"),
    ("3", "c", "By category (exact)"),
    ("4", "i", "By book ID (exact)"),
    ("5", "p", "By publisher (exact)"),
    ("0", "x", "Back"),
]
RESERVE_OPTIONS = [
    ("1", "r", "Reserve a book (join queue)"),
    ("2", "c", "Cancel my reservation"),
    ("0", "x", "Back"),
]

BOOK_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"), ("Category", "Category"),
    ("Publisher", "Publisher"), ("PublishTime", "Published"), ("NumStorage", "Stock"),
    ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved"),
]

HELP_INPUT_FORMATS = """
INPUT FORMAT INSTRUCTIONS
  Student ID : 1-20 letters or digits only (no spaces or symbols).
  Name       : 1-20 characters; Chinese or English letters, spaces, . ' -
  Password   : cannot be empty; up to 64 characters. Stored as an MD5 hash.
  Contact    : optional; phone number (digits, + - ( ) allowed) or email, max 30 characters.
  Book ID    : 1-30 characters (ISBN recommended); letters, digits, - _ .
  Title      : 1-30 characters.   Author: 1-20 characters.
  Category   : optional, 1-10 characters.   Publisher: optional, 1-30 characters.
  Dates      : YYYY-MM-DD (e.g. 2024-03-15).
  Stock      : non-negative whole number.
  Role       : 0 = regular user, 1 = administrator.
  Files      : .json or .csv; provide a path such as data/export/books.json.
"""

HELP_FUNCTIONS = """
FUNCTION DESCRIPTIONS
  Borrow      : Borrow an available book (max 5 books at a time, 30-day loan period).
  Return      : Return a borrowed book; stock is restored and the reservation queue is checked.
  Reserve     : Join the queue for a book that is out of stock (queue number is shown).
  My records  : View your current loans (with due dates), reservations and history.
  Search      : Find books by title (fuzzy), author, category, book ID or publisher.
  Admin       : Manage users (CRUD, roles), books (CRUD), circulation, statistics and data.
  Statistics  : Totals, low-stock books (< 3 copies), circulation ranking and PNG charts.
  Data        : Export/import JSON and CSV, create or restore database backups, view logs.
"""

HELP_SHORTCUTS = """
SHORTCUT KEYS
  Type the option number or the letter in brackets, e.g. 'b' for Borrow.
  Type ?              : show shortcut help in any menu.
  Type /cancel        : abort the current entry and return to the previous menu.
  x                   : back to the previous menu (logout from the top user menu).
  q                   : exit the system (main menu).
  Confirmation prompts accept y (yes) or anything else (no) - the default is no.
"""


def _require_admin():
    if not auth_service.is_admin():
        print("Access denied: administrator privileges are required.")
        log_error("ACCESS_DENIED", f"user={getattr(auth_service.current_user, 'get', lambda *_: None)('StudentId')}")
        return False
    return True


def _run_action(action, *args):
    try:
        action(*args)
    except CancelInput:
        print("\nAction cancelled. Returning to the previous menu.")


def _role_name(value):
    return "Administrator" if int(value or 0) == 1 else "Regular user"


def _ask_existing_student():
    sid = prompt("Student ID", validator.validate_student_id)
    if user_service.get_user_by_id(sid) is None:
        print(f"  No user found with student ID '{sid}'.")
        return None
    return sid


def _ask_existing_book():
    bid = prompt("Book ID", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print(f"  No book found with ID '{bid}'.")
        return None
    return book


def _path_validator(value):
    return validator.validate_text(value, "File path", 255)


# ---------------------------------------------------------------- main flow

def run_application():
    """Top-level main menu loop."""
    while True:
        try:
            choice = choose("MAIN MENU - LIBRARY MANAGEMENT SYSTEM", MAIN_OPTIONS)
            if choice == "1":
                login_flow()
            elif choice == "2":
                register_flow()
            elif choice == "3":
                show_system_info()
            elif choice == "4":
                help_menu()
            elif choice == "0":
                if confirm("Exit the system?"):
                    print("Thank you for using the Library Management System. Goodbye!")
                    return
        except CancelInput:
            print("\nAction cancelled.")
        except (KeyboardInterrupt, EOFError):
            raise
        except Exception as exc:  # noqa: BLE001 - the program must not crash
            log_error("MENU", f"unexpected error: {exc.__class__.__name__}: {exc}")
            print("An unexpected error occurred. The action was cancelled; see logs/system.log.")


def login_flow():
    print_banner("USER LOGIN")
    try:
        student_id = prompt("Student ID", validator.validate_student_id)
        password = prompt_secret("Password", validator.validate_password)
    except CancelInput:
        print("Login cancelled.")
        return
    ok, message = auth_service.login(student_id, password)
    print(message)
    if not ok:
        pause()
        return
    try:
        if auth_service.is_admin():
            admin_menu()
        else:
            user_menu()
    finally:
        auth_service.logout()
        print("You have logged out.")


def register_flow():
    print_banner("USER REGISTRATION")
    try:
        student_id = prompt("Student ID (letters/digits, max 20)", validator.validate_student_id)
        if user_service.get_user_by_id(student_id) is not None:
            print(f"  Student ID '{student_id}' is already registered.")
            return
        name = prompt("Name (max 20 characters)", validator.validate_name)
        password = prompt_secret("Password", validator.validate_password)
        confirm_password = prompt_secret("Confirm password", validator.validate_password)
        if password != confirm_password:
            print("  Passwords do not match. Registration cancelled.")
            return
        tel = prompt("Contact phone or email (optional)", validator.validate_tel, required=False)
    except CancelInput:
        print("Registration cancelled.")
        return
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    print(message)


def show_system_info():
    print_banner("SYSTEM INFORMATION")
    print(f"  Database mode   : {db_mode_manager.current_mode or settings.DB_MODE}")
    print(f"  Database file   : {db_manager.db_path}")
    print(f"  Connection test : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"  Log file        : {settings.FILE_PATHS['log_file']}")
    print(f"  Charts folder   : {settings.FILE_PATHS['charts_dir']}")
    print(f"  Backup folder   : {settings.FILE_PATHS['backup_dir']}")
    auto = "running" if backup_manager.is_running() else "stopped"
    print(f"  Auto backup     : {auto} (every {settings.AUTO_BACKUP_INTERVAL_SECONDS // 3600} hour(s))")
    print(f"  Loan period     : {settings.LOAN_PERIOD_DAYS} days")
    print(f"  Borrow limit    : {settings.MAX_BORROW_LIMIT} books per user")
    summary = stats_service.get_summary()
    print(f"  Books / users   : {summary['total_books']} / {summary['total_users']}")
    print("  Table structures:")
    for table, columns in db_manager.describe_tables().items():
        names = ", ".join(f"{col['name']} {col['type']}" for col in columns) or "(unavailable)"
        print(f"    {table}: {names}")
    pause()


def help_menu():
    while True:
        choice = choose("HELP", HELP_OPTIONS)
        if choice == "1":
            print(HELP_INPUT_FORMATS)
        elif choice == "2":
            print(HELP_FUNCTIONS)
        elif choice == "3":
            print(HELP_SHORTCUTS)
        elif choice == "0":
            return
        pause()


# ---------------------------------------------------------------- regular user

def user_menu():
    while True:
        user = auth_service.current_user
        if user is None:
            return
        sid = user["StudentId"]
        choice = choose(f"USER MENU - {user['Name']} ({sid})", USER_OPTIONS)
        if choice == "1":
            _run_action(borrow_flow, sid)
        elif choice == "2":
            _run_action(return_flow, sid)
        elif choice == "3":
            _run_action(reserve_flow, sid)
        elif choice == "4":
            _run_action(show_records, sid)
        elif choice == "5":
            _run_action(search_books_flow)
        elif choice == "6":
            _run_action(view_book_status_flow)
        elif choice == "0":
            return


def borrow_flow(student_id):
    book_id = prompt("Book ID to borrow", validator.validate_book_id)
    _, message = borrow_service.borrow_book(student_id, book_id)
    print(f"  {message}")


def return_flow(student_id):
    book_id = prompt("Book ID to return", validator.validate_book_id)
    _, message = borrow_service.return_book(student_id, book_id)
    print(f"  {message}")


def reserve_flow(student_id):
    choice = choose("RESERVATION", RESERVE_OPTIONS)
    if choice == "0":
        return
    book_id = prompt("Book ID", validator.validate_book_id)
    if choice == "1":
        ok, message = borrow_service.reserve_book(student_id, book_id)
    else:
        ok, message = borrow_service.cancel_reservation(student_id, book_id)
    print(f"  {message}")


def show_records(student_id):
    records = borrow_service.get_user_records(student_id)
    if records is None:
        print("  User records are unavailable.")
        return
    print_banner("MY CIRCULATION RECORDS")
    print("Current loans:")
    print_records(records["current"],
                  [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
                   ("DueDate", "Due"), ("Overdue", "Status")],
                  "No current loans.")
    print("\nReservations:")
    print_records(records["reservations"],
                  [("BookId", "Book ID"), ("BookName", "Title"), ("BookingState", "Queue No."),
                   ("BorrowTime", "Requested")],
                  "No reservations.")
    print("\nPast records:")
    print_records(records["history"],
                  [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
                   ("ReturnTime", "Returned")],
                  "No past records.")
    pause()


def search_books_flow():
    choice = choose("SEARCH BOOKS", SEARCH_OPTIONS)
    if choice == "0":
        return
    fields = {
        "1": ("title", "Title keyword"),
        "2": ("author", "Author name"),
        "3": ("category", "Category"),
        "4": ("book_id", "Book ID"),
        "5": ("publisher", "Publisher name"),
    }
    key, label = fields[choice]
    keyword = prompt(label, lambda v: validator.validate_text(v, label, 30))
    results = book_service.search_books(**{key: keyword})
    print_records(results, BOOK_COLUMNS, "No books match your search.")
    pause()


def view_book_status_flow():
    book = _ask_existing_book()
    if book is None:
        return
    status = borrow_service.get_book_status(book["BookId"])
    if status is None:
        print("  Book status is unavailable.")
        return
    info = status["book"]
    print_banner(f"BOOK STATUS - {info.get('BookName') or ''}")
    labels = [("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"), ("Category", "Category"),
              ("Publisher", "Publisher"), ("PublishTime", "Published"), ("NumStorage", "Stock"),
              ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved")]
    for key, label in labels:
        value = info.get(key)
        print(f"  {label:<12}: {'-' if value in (None, '') else value}")
    print("\nCurrent loans:")
    print_records(status["loans"],
                  [("StudentId", "Student ID"), ("BorrowTime", "Borrowed"),
                   ("DueDate", "Due"), ("Overdue", "Overdue")],
                  "No active loans.")
    print("\nReservation queue:")
    print_records(status["reservations"],
                  [("BookingState", "Queue No."), ("StudentId", "Student ID"), ("BorrowTime", "Requested")],
                  "No reservations.")
    pause()


# ---------------------------------------------------------------- administrator

def admin_menu():
    if not _require_admin():
        return
    while True:
        user = auth_service.current_user
        if user is None:
            return
        choice = choose(f"ADMINISTRATOR MENU - {user['Name']}", ADMIN_OPTIONS)
        if choice == "1":
            user_management_menu()
        elif choice == "2":
            book_management_menu()
        elif choice == "3":
            circulation_management_menu()
        elif choice == "4":
            statistics_menu()
        elif choice == "5":
            data_management_menu()
        elif choice == "6":
            user_menu()
        elif choice == "0":
            return


def user_management_menu():
    if not _require_admin():
        return
    while True:
        choice = choose("USER MANAGEMENT", USER_MGMT_OPTIONS)
        if choice == "1":
            _run_action(list_users)
        elif choice == "2":
            _run_action(view_user)
        elif choice == "3":
            _run_action(register_flow)
        elif choice == "4":
            _run_action(update_user_flow)
        elif choice == "5":
            _run_action(change_role_flow)
        elif choice == "6":
            _run_action(delete_user_flow)
        elif choice == "0":
            return


def list_users():
    users = []
    for user in user_service.get_all_users():
        item = dict(user)
        item["Role"] = _role_name(user.get("IsAdmin"))
        users.append(item)
    print_records(users, [("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
                          ("tel", "Contact"), ("CreateTime", "Created")])
    pause()


def view_user():
    sid = _ask_existing_student()
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    print_banner(f"USER DETAILS - {sid}")
    print(f"  Student ID : {user['StudentId']}")
    print(f"  Name       : {user['Name']}")
    print(f"  Role       : {_role_name(user['IsAdmin'])}")
    print(f"  Contact    : {user.get('tel') or '-'}")
    print(f"  Created    : {user.get('CreateTime')}")
    records = borrow_service.get_user_records(sid) or {"current": [], "history": [], "reservations": []}
    print(f"  Current loans: {len(records['current'])}, reservations: {len(records['reservations'])}, "
          f"past records: {len(records['history'])}")
    pause()


def update_user_flow():
    sid = _ask_existing_student()
    if sid is None:
        return
    print("  Leave a field empty to keep its current value.")
    name = prompt("New name", validator.validate_name, required=False)
    password = prompt_secret("New password", validator.validate_password, required=False)
    tel = prompt("New contact (enter '-' to clear)",
                 lambda v: (True, "") if v == "-" else validator.validate_tel(v), required=False)
    if tel == "-":
        tel_value = ""
    else:
        tel_value = tel if tel else None
    ok, message = user_service.update_user(sid, name=name or None,
                                           password=password or None, tel=tel_value)
    print(f"  {message}")


def change_role_flow():
    sid = _ask_existing_student()
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    print(f"  Current role: {_role_name(user['IsAdmin'])}")
    role = prompt("New role (0 = regular user, 1 = administrator)", validator.validate_role)
    if int(role) == 0 and sid == auth_service.current_user["StudentId"]:
        print("  You cannot remove your own administrator rights.")
        return
    ok, message = user_service.set_user_role(sid, int(role))
    print(f"  {message}")


def delete_user_flow():
    sid = _ask_existing_student()
    if sid is None:
        return
    if sid == auth_service.current_user["StudentId"]:
        print("  You cannot delete the account you are logged in with.")
        return
    if not confirm(f"Are you sure you want to delete user '{sid}'? This cannot be undone"):
        print("  Deletion cancelled.")
        return
    ok, message = user_service.delete_user(sid)
    print(f"  {message}")


def book_management_menu():
    if not _require_admin():
        return
    while True:
        choice = choose("BOOK MANAGEMENT", BOOK_MGMT_OPTIONS)
        if choice == "1":
            _run_action(add_book_flow)
        elif choice == "2":
            _run_action(search_books_flow)
        elif choice == "3":
            _run_action(view_book_status_flow)
        elif choice == "4":
            _run_action(update_book_flow)
        elif choice == "5":
            _run_action(delete_book_flow)
        elif choice == "6":
            _run_action(list_all_books)
        elif choice == "0":
            return


def add_book_flow():
    title = prompt("Book title (max 30)", validator.validate_book_title)
    book_id = prompt("Book ID / ISBN (max 30)", validator.validate_book_id)
    if book_service.get_book_by_id(book_id) is not None:
        print(f"  A book with ID '{book_id}' already exists.")
        return
    author = prompt("Author (max 20)", validator.validate_author)
    category = prompt("Category (optional, max 10)", validator.validate_category, required=False)
    publisher = prompt("Publisher (optional, max 30)", validator.validate_publisher, required=False)
    publish_time = prompt("Publication date (optional, YYYY-MM-DD)",
                          validator.validate_optional_date, required=False)
    stock = prompt("Stock quantity (non-negative integer)",
                   lambda v: validator.validate_non_negative_int(v, "Stock quantity"))
    ok, message = book_service.add_book(title, book_id, author, category or None,
                                        publisher or None, publish_time or None, int(stock))
    print(f"  {message}")


def list_all_books():
    print_records(book_service.get_all_books(), BOOK_COLUMNS, "No books in the library.")
    pause()


def update_book_flow():
    book = _ask_existing_book()
    if book is None:
        return
    print("  Leave a field empty to keep it. Enter '-' to clear an optional field.")
    title = prompt("New title", validator.validate_book_title, required=False)
    author = prompt("New author", validator.validate_author, required=False)
    category = prompt("New category", lambda v: (True, "") if v == "-" else validator.validate_category(v),
                      required=False)
    publisher = prompt("New publisher", lambda v: (True, "") if v == "-" else validator.validate_publisher(v),
                       required=False)
    publish_time = prompt("New publication date",
                          lambda v: (True, "") if v == "-" else validator.validate_optional_date(v),
                          required=False)
    stock = prompt("New stock quantity", lambda v: validator.validate_non_negative_int(v, "Stock quantity"),
                   required=False)

    def cleared(value):
        if value == "-":
            return ""
        return value or None

    ok, message = book_service.update_book(
        book["BookId"],
        book_name=title or None,
        auth=author or None,
        category=cleared(category),
        publisher=cleared(publisher),
        publish_time=cleared(publish_time),
        num_storage=stock or None,
    )
    print(f"  {message}")
    if ok:
        updated = book_service.get_book_by_id(book["BookId"])
        if updated:
            print(f"  Current record: '{updated['BookName']}' by {updated['Auth']}, "
                  f"stock {updated['NumStorage']}, available {updated['NumCanBorrow']}.")


def delete_book_flow():
    book = _ask_existing_book()
    if book is None:
        return
    if not confirm(f"Delete book '{book['BookName']}' ({book['BookId']})? This cannot be undone"):
        print("  Deletion cancelled.")
        return
    ok, message = book_service.delete_book(book["BookId"])
    print(f"  {message}")


def circulation_management_menu():
    if not _require_admin():
        return
    while True:
        choice = choose("CIRCULATION MANAGEMENT", CIRC_OPTIONS)
        if choice == "1":
            _run_action(_for_student, borrow_flow)
        elif choice == "2":
            _run_action(_for_student, return_flow)
        elif choice == "3":
            _run_action(_for_student, reserve_flow)
        elif choice == "4":
            _run_action(_for_student, show_records)
        elif choice == "5":
            _run_action(active_loans_list)
        elif choice == "0":
            return


def _for_student(action):
    sid = _ask_existing_student()
    if sid is not None:
        action(sid)


def active_loans_list():
    loans = borrow_service.get_active_loans()
    print_records(loans, [("StudentId", "Student ID"), ("BookId", "Book ID"), ("BookName", "Title"),
                          ("BorrowTime", "Borrowed"), ("DueDate", "Due"), ("Status", "Status")],
                  "No active loans.")
    pause()


def statistics_menu():
    if not _require_admin():
        return
    while True:
        choice = choose("SYSTEM STATISTICS", STATS_OPTIONS)
        if choice == "1":
            _run_action(show_summary)
        elif choice == "2":
            _run_action(show_low_stock)
        elif choice == "3":
            _run_action(show_frequency)
        elif choice == "4":
            _run_action(generate_charts)
        elif choice == "5":
            _run_action(clean_charts)
        elif choice == "0":
            return


def show_summary():
    summary = stats_service.get_summary()
    print_banner("SYSTEM SUMMARY")
    print(f"  Total books          : {summary['total_books']}")
    print(f"  Total stock copies   : {summary['total_copies']}")
    print(f"  Total users          : {summary['total_users']}")
    print(f"  Current loans        : {summary['active_loans']}")
    print(f"  Overdue loans        : {summary['overdue_loans']}")
    print(f"  Current reservations : {summary['active_reservations']}")
    pause()


def show_low_stock():
    rows = stats_service.get_low_stock_books()
    print_banner(f"BOOKS WITH INSUFFICIENT STOCK (fewer than {settings.LOW_STOCK_THRESHOLD})")
    print_records(rows, [("BookName", "Title"), ("BookId", "Book ID"), ("NumStorage", "Stock")],
                  "No books with insufficient stock.")
    pause()


def show_frequency():
    rows = stats_service.get_circulation_frequency()
    print_banner("CIRCULATION FREQUENCY (sorted)")
    print_records(rows, [("BookName", "Title"), ("BookId", "Book ID"), ("Times", "Circulations")],
                  "No circulation data.")
    pause()


def generate_charts():
    frequency = stats_service.get_circulation_frequency()
    categories = stats_service.get_category_distribution()
    circulation_pairs = [(row["BookName"], int(row["Times"] or 0)) for row in frequency[:10]]
    category_pairs = [(row["Category"], int(row["Count"] or 0)) for row in categories]
    if not circulation_pairs and not category_pairs:
        print("  No data available for charts.")
        return
    paths = chart_generator.generate_circulation_charts(circulation_pairs, category_pairs)
    if paths:
        print("  Charts saved:")
        for path in paths:
            print(f"    {path}")
    else:
        print("  No charts were generated. Check that matplotlib is installed and see logs/system.log.")


def clean_charts():
    removed = chart_generator.clean_old_charts()
    print(f"  Removed {removed} outdated chart file(s).")


def data_management_menu():
    if not _require_admin():
        return
    while True:
        choice = choose("DATA IMPORT / EXPORT AND BACKUP", DATA_OPTIONS)
        if choice == "1":
            _run_action(export_users_flow)
        elif choice == "2":
            _run_action(export_books_flow)
        elif choice == "3":
            _run_action(import_users_flow)
        elif choice == "4":
            _run_action(import_books_flow)
        elif choice == "5":
            _run_action(backup_flow)
        elif choice == "6":
            _run_action(restore_flow)
        elif choice == "7":
            _run_action(show_logs)
        elif choice == "0":
            return


def _optional_path(label):
    raw = prompt(label, _path_validator, required=False)
    return raw or None


def export_users_flow():
    ok, message = data_transfer_service.export_users_csv(_optional_path("Output CSV path (Enter for default)"))
    print(f"  {message}")


def export_books_flow():
    ok, message = data_transfer_service.export_books_json(_optional_path("Output JSON path (Enter for default)"))
    print(f"  {message}")


def import_users_flow():
    path = prompt("Path to user file (.json or .csv)", _path_validator)
    ok, message = data_transfer_service.import_users(path)
    print(f"  {message}")


def import_books_flow():
    path = prompt("Path to book file (.json or .csv)", _path_validator)
    ok, message = data_transfer_service.import_books(path)
    print(f"  {message}")


def backup_flow():
    path = backup_manager.backup_database()
    print(f"  Backup created: {path}" if path else "  Backup failed. See logs/system.log.")


def restore_flow():
    backups = backup_manager.list_backups()
    if backups:
        print("  Available backups:")
        for index, path in enumerate(backups, start=1):
            print(f"    [{index}] {os.path.basename(path)}")
    else:
        print("  No backup files found in data/backup. You can still enter a full file path.")
    raw = prompt("Backup number or full file path", _path_validator)
    if raw.isdigit() and backups and 1 <= int(raw) <= len(backups):
        path = backups[int(raw) - 1]
    else:
        path = raw
    print("  WARNING: restoring replaces the current database. A safety backup is created first.")
    if not confirm("Restore from this backup?"):
        print("  Restore cancelled.")
        return
    if backup_manager.restore_database(path):
        print("  Restore completed successfully.")
    else:
        print("  Restore failed. The file may be missing or invalid; see logs/system.log.")


def show_logs():
    path = settings.FILE_PATHS["log_file"]
    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()[-30:]
    except FileNotFoundError:
        print("  No log file has been created yet.")
        return
    except PermissionError:
        print("  Permission denied while reading the log file.")
        return
    except OSError as exc:
        log_error("SHOW_LOGS", f"{exc}")
        print("  The log file could not be read.")
        return
    print_banner("RECENT SYSTEM LOG ENTRIES")
    for line in lines:
        print(line.rstrip())
    pause()
