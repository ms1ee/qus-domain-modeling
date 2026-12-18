"""Multi-level command-line menus for guests, regular users and administrators."""
import os

from config.database_mode import db_mode_manager
from config.settings import BORROW_LIMITS, FILE_PATHS, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.statistics_service import statistics_service
from services.user_service import user_service
from utils.database import db_manager
from utils.validators import validator
from ui.console import (
    CancelOperation, GoToMain, ask, ask_password, confirm, notice, pause,
    print_dict_table, print_kv, print_title, report, run_menu,
)

SEARCH_CRITERIA = {
    "1": ("title", "Title (fuzzy match)"),
    "2": ("author", "Author (exact match)"),
    "3": ("category", "Category (exact match)"),
    "4": ("id", "Book ID (exact match)"),
    "5": ("publisher", "Publisher (exact match)"),
}
BOOK_HEADERS = ["Book ID", "Title", "Author", "Category", "Publisher", "Published",
                "Stock", "Available", "Reserved"]
BOOK_KEYS = ["BookId", "BookName", "Auth", "Category", "Publisher", "PublishTime",
             "NumStorage", "Available", "NumBookinged"]
CIRC_HEADERS = ["Book ID", "Title", "Borrowed", "Due", "Returned", "Status"]
CIRC_KEYS = ["BookId", "BookName", "BorrowTime", "due_date", "ReturnTime", "Status"]

MAIN_HELP = """Main menu:
  1 / l  User login          2 / r  User registration
  3 / i  System information  4 / g  Help information
  0      Exit the program
Shortcuts: h = help, m = main menu (from any submenu), 0 = back.
Enter !cancel at any input prompt to abort the current operation."""

INPUT_HELP = """Input format instructions:
  Student ID : 4-10 letters or digits, no special characters
  Name       : 1-20 characters; letters, Chinese characters, spaces, . ' -
  Password   : 6-32 characters, no spaces
  Contact    : optional, up to 30 characters (phone number or e-mail)
  Book ID    : 1-30 characters; letters, digits and hyphens (ISBN recommended)
  Title      : 1-30 characters; Author: 1-20; Category: 1-10; Publisher: 1-30
  Date       : YYYY-MM-DD (checked for real calendar dates)
  Stock      : non-negative whole number
  Any prompt : type !cancel to abort"""

FUNCTION_HELP = f"""Function descriptions:
  Borrow      : checks identity, stock, duplicates and your borrowing limit
                ({BORROW_LIMITS['user']} books for users, {BORROW_LIMITS['admin']} for administrators).
  Return      : closes the loan, restores stock and reports late returns.
  Reserve     : joins the queue for a book that is out of stock (max = stock quantity).
  Cancel      : removes your reservation from the queue.
  History     : shows borrowed items, reservations and past records.
  Search      : fuzzy title search or exact author/category/ID/publisher search.
  Book status : shows stock, availability, borrowers and reservation queue.
  Administrators also manage users, books, circulation, statistics (charts),
  data import/export (JSON/CSV) and database backups.
  Loan period: {LOAN_PERIOD_DAYS} days."""

SHORTCUT_HELP = """Shortcut keys:
  Every menu item can be selected by its number or by its letter shortcut.
  h = help for the current menu    0 = back (or logout/exit)
  m = jump straight to the main menu    !cancel = abort the current input"""

USER_HELP = """Regular user menu:
  l borrow   r return   v reserve   c cancel reservation
  y history  s search   d book status
  0 logs out and returns to the main menu."""

ADMIN_HELP = """Administrator menu:
  u user management   k book management   j circulation management
  t statistics        x data import/export and backup
  r regular user functions (same as a user's menu)
  0 logs out and returns to the main menu."""

BOOK_HELP = """Book management:
  Add: all 7 fields are asked; the Book ID must be unique.
  Update: leave a field blank to keep its value. Stock changes keep loans intact.
  Delete: only allowed when no copy is on loan and no reservation is queued."""

USER_MGMT_HELP = """User management:
  Deleting a user requires confirmation and fails while the user has books on loan.
  Permission changes: 1 = administrator, 0 = regular user (last admin is protected)."""


def guarded(permission, func):
    """Wrap a menu action so it runs only when the current role holds the permission."""
    def wrapper():
        if not auth_service.has_permission(permission):
            report(False, "You do not have permission to perform this action.")
            return
        func()
    return wrapper


def _check_output_path(value):
    if not value.lower().endswith((".json", ".csv")):
        return False, "The file name must end with .json or .csv."
    return True, ""


def _check_input_path(value):
    if not value.lower().endswith((".json", ".csv")):
        return False, "Only .json and .csv files can be imported."
    if not os.path.isfile(value):
        return False, "File not found."
    return True, ""


def _check_backup_path(value):
    if not value.lower().endswith(".db"):
        return False, "Backup files end with .db."
    if not os.path.isfile(value):
        return False, "File not found."
    return True, ""


def _with_available(rows):
    return [dict(row, Available=row["NumCanBorrow"] - row["NumBookinged"]) for row in rows]


def _check_choice(valid_values, message):
    return lambda value: (value in valid_values, message)


# ----------------------------------------------------------------- main & guest
def main_menu():
    run_menu("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", [
        ("1", "l", "User login", login_flow),
        ("2", "r", "User registration", register_flow),
        ("3", "i", "System information", system_info),
        ("4", "g", "Help information", help_menu),
    ], help_text=MAIN_HELP, root=True)


def login_flow():
    print_title("User Login")
    print("  Enter !cancel at any prompt to abort.")
    student_id = ask("Student ID", validator.validate_student_id)
    password = ask_password("Password")
    ok, message = auth_service.login(student_id, password)
    if not ok:
        report(False, message)
        return
    print(f"\n  {message}")
    pause()
    try:
        if auth_service.is_admin():
            admin_menu()
        else:
            user_menu()
    finally:
        auth_service.logout()


def register_flow():
    print_title("User Registration")
    student_id = ask("Student ID (4-10 letters/digits)", validator.validate_student_id)
    name = ask("Name (1-20 characters)", validator.validate_name)
    password = ask_password("Password (6-32 characters, no spaces)",
                            validator.validate_password, confirm=True)
    contact = ask("Contact phone/e-mail (optional)", validator.validate_contact, optional=True)
    ok, message = user_service.register_user(student_id, name, password, contact or None)
    report(ok, message)


def system_info():
    print_title("System Information")
    summary = statistics_service_summary()
    print_kv("Database mode", db_mode_manager.mode or "not selected")
    print_kv("Database file", db_manager.db_path)
    print_kv("Connection", "OK" if db_manager.test_connection() else "FAILED")
    print_kv("Total books", summary["total_books"])
    print_kv("Total users", summary["total_users"])
    print_kv("Active loans", summary["active_loans"])
    print_kv("Active reservations", summary["active_reservations"])
    print_kv("Data directory", FILE_PATHS["data_dir"])
    print_kv("Log file", FILE_PATHS["log_file"])
    print_kv("Backup directory", FILE_PATHS["backup_dir"])
    print_kv("Charts directory", FILE_PATHS["charts_dir"])
    print_kv("Borrow limits", f"users {BORROW_LIMITS['user']}, admins {BORROW_LIMITS['admin']}")
    print_kv("Loan period (days)", LOAN_PERIOD_DAYS)
    pause()


def statistics_service_summary():
    return statistics_service.get_summary()


def help_menu():
    run_menu("HELP INFORMATION", [
        ("1", "", "Input format instructions", lambda: _show_text("Input Formats", INPUT_HELP)),
        ("2", "", "Function descriptions", lambda: _show_text("Function Descriptions", FUNCTION_HELP)),
        ("3", "", "Shortcut keys", lambda: _show_text("Shortcut Keys", SHORTCUT_HELP)),
    ], help_text=SHORTCUT_HELP)


def _show_text(title, text):
    print_title(title)
    print(text)
    pause()


# ------------------------------------------------------------------ user menus
def user_menu():
    user = auth_service.current_user
    run_menu(f"USER MENU - {user['Name']} ({user['StudentId']})", [
        ("1", "l", "Borrow a book", guarded("borrow", borrow_action)),
        ("2", "r", "Return a book", guarded("return", return_action)),
        ("3", "v", "Reserve a book (queue)", guarded("reserve", reserve_action)),
        ("4", "c", "Cancel a reservation", guarded("reserve", cancel_reservation_action)),
        ("5", "y", "My circulation history", guarded("query", my_history_action)),
        ("6", "s", "Search books", guarded("query", search_books_flow)),
        ("7", "d", "Book status details", guarded("query", book_status_action)),
    ], help_text=USER_HELP, back_label="Logout")


def borrow_action():
    sid = auth_service.student_id()
    book_id = ask("Book ID", validator.validate_book_id)
    ok, message = borrow_service.borrow_book(sid, book_id)
    report(ok, message)


def return_action():
    sid = auth_service.student_id()
    book_id = ask("Book ID", validator.validate_book_id)
    ok, message = borrow_service.return_book(sid, book_id)
    report(ok, message)


def reserve_action():
    sid = auth_service.student_id()
    book_id = ask("Book ID", validator.validate_book_id)
    ok, message = borrow_service.reserve_book(sid, book_id)
    report(ok, message)


def cancel_reservation_action():
    sid = auth_service.student_id()
    book_id = ask("Book ID", validator.validate_book_id)
    ok, message = borrow_service.cancel_reservation(sid, book_id)
    report(ok, message)


def my_history_action():
    show_circulation(auth_service.student_id())


def show_circulation(student_id):
    data = borrow_service.get_user_circulation(student_id)
    print_title(f"Circulation Record - {student_id}")
    print("\n  [Currently borrowed]")
    print_dict_table(CIRC_HEADERS, CIRC_KEYS, data["borrowed"])
    print("\n  [Reservation queue]")
    print_dict_table(CIRC_HEADERS, CIRC_KEYS, data["reserved"])
    print("\n  [Past records (returned)]")
    print_dict_table(CIRC_HEADERS, CIRC_KEYS, data["history"])
    pause()


def search_books_flow():
    print_title("Search Books")
    for key, (_criterion, label) in SEARCH_CRITERIA.items():
        print(f"  {key}. {label}")
    choice = ask("Choose search type (1-5)", _check_choice(SEARCH_CRITERIA, "Enter a number from 1 to 5."))
    criterion = SEARCH_CRITERIA[choice][0]
    keyword = ask("Keyword", validator.validate_search_keyword)
    rows = _with_available(book_service.search_books(criterion, keyword))
    print(f"\n  Found {len(rows)} book(s).")
    print_dict_table(BOOK_HEADERS, BOOK_KEYS, rows)
    pause()


def book_status_action():
    book_id = ask("Book ID", validator.validate_book_id)
    show_book_status(book_id)


def show_book_status(book_id):
    book = book_service.get_book_by_id(book_id)
    if book is None:
        report(False, "Book not found.")
        return
    on_loan = book["NumStorage"] - book["NumCanBorrow"]
    available = book["NumCanBorrow"] - book["NumBookinged"]
    print_title(f"Book Status - {book['BookName']}")
    print_kv("Book ID", book["BookId"])
    print_kv("Title", book["BookName"])
    print_kv("Author", book["Auth"])
    print_kv("Category", book["Category"])
    print_kv("Publisher", book["Publisher"])
    print_kv("Publication date", book["PublishTime"])
    print_kv("Total stock", book["NumStorage"])
    print_kv("On loan", on_loan)
    print_kv("Available", available)
    print_kv("Reservations", book["NumBookinged"])
    loans = [r for r in borrow_service.get_active_loans() if r["BookId"] == book["BookId"]]
    queue = [r for r in borrow_service.get_reservations() if r["BookId"] == book["BookId"]]
    print("\n  [Current borrowers]")
    print_dict_table(["Student ID", "Borrowed", "Due", "Status"],
                     ["StudentId", "BorrowTime", "due_date", "Status"], loans)
    print("\n  [Reservation queue]")
    print_dict_table(["Queue no.", "Student ID", "Requested"],
                     ["BookingState", "StudentId", "BorrowTime"], queue)
    pause()


def list_books_action():
    rows = _with_available(book_service.get_all_books())
    print_title("All Books")
    print_dict_table(BOOK_HEADERS, BOOK_KEYS, rows)
    pause()


# ----------------------------------------------------------------- admin menus
def admin_menu():
    user = auth_service.current_user
    run_menu(f"ADMINISTRATOR MENU - {user['Name']} ({user['StudentId']})", [
        ("1", "u", "User management", guarded("user_management", user_management_menu)),
        ("2", "k", "Book management", guarded("book_management", book_management_menu)),
        ("3", "j", "Circulation management", guarded("circulation_management", circulation_menu)),
        ("4", "t", "System statistics", guarded("statistics", statistics_menu)),
        ("5", "x", "Data import/export and backup", guarded("data_export", data_menu)),
        ("6", "r", "Regular user functions", guarded("borrow", user_menu)),
    ], help_text=ADMIN_HELP, back_label="Logout")


def user_management_menu():
    run_menu("USER MANAGEMENT", [
        ("1", "l", "List all users", list_users_action),
        ("2", "v", "View user details", view_user_action),
        ("3", "a", "Add user", register_flow),
        ("4", "u", "Update user information", update_user_action),
        ("5", "d", "Delete user", delete_user_action),
        ("6", "p", "Change user permission", change_permission_action),
    ], help_text=USER_MGMT_HELP)


def list_users_action():
    rows = user_service.get_all_users()
    rows = [dict(r, Role="Administrator" if r["IsAdmin"] == 1 else "Regular user") for r in rows]
    print_title("All Users")
    print_dict_table(["Student ID", "Name", "Role", "Contact", "Created"],
                     ["StudentId", "Name", "Role", "tel", "CreateTime"], rows)
    pause()


def view_user_action():
    student_id = ask("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        report(False, "User not found.")
        return
    print_title(f"User Details - {student_id}")
    print_kv("Student ID", user["StudentId"])
    print_kv("Name", user["Name"])
    print_kv("Role", "Administrator" if user["IsAdmin"] == 1 else "Regular user")
    print_kv("Contact", user["tel"])
    print_kv("Created", user["CreateTime"])
    print_kv("Last updated", user["UpdateTime"])
    circulation = borrow_service.get_user_circulation(student_id)
    print_kv("Books on loan", len(circulation["borrowed"]))
    print_kv("Reservations", len(circulation["reserved"]))
    pause()


def update_user_action():
    student_id = ask("Student ID to update", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        report(False, "User not found.")
        return
    print("  Leave a field blank to keep its current value.")
    name = ask(f"New name [{user['Name']}]", validator.validate_name, optional=True)
    contact = ask(f"New contact [{user['tel'] or '-'}]", validator.validate_contact, optional=True)
    password = ask_password("New password (blank to keep)", validator.validate_password, optional=True)
    ok, message = user_service.update_user(student_id, name=name or None,
                                           tel=contact or None, password=password or None)
    report(ok, message)


def delete_user_action():
    student_id = ask("Student ID to delete", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        report(False, "User not found.")
        return
    if student_id == auth_service.student_id():
        report(False, "You cannot delete the account you are logged into.")
        return
    if not confirm(f"Delete user '{user['Name']}' ({student_id})? This cannot be undone"):
        notice("Deletion cancelled.")
        return
    ok, message = user_service.delete_user(student_id)
    report(ok, message)


def change_permission_action():
    student_id = ask("Student ID", validator.validate_student_id)
    if student_id == auth_service.student_id():
        report(False, "You cannot change your own permission.")
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        report(False, "User not found.")
        return
    current = "Administrator" if user["IsAdmin"] == 1 else "Regular user"
    print(f"  Current role of {student_id}: {current}")
    role = ask("New role: 1 = Administrator, 0 = Regular user",
               _check_choice(("0", "1"), "Enter 0 or 1."))
    if not confirm(f"Change role of {student_id} to {'Administrator' if role == '1' else 'Regular user'}?"):
        notice("Permission change cancelled.")
        return
    ok, message = user_service.set_admin_flag(student_id, role == "1")
    report(ok, message)


def book_management_menu():
    run_menu("BOOK MANAGEMENT", [
        ("1", "a", "Add book", add_book_action),
        ("2", "u", "Update book", update_book_action),
        ("3", "d", "Delete book", delete_book_action),
        ("4", "s", "Search books", search_books_flow),
        ("5", "t", "Book status details", book_status_action),
        ("6", "l", "List all books", list_books_action),
    ], help_text=BOOK_HELP)


def add_book_action():
    print_title("Add Book")
    title = ask("Book title (1-30 characters)", validator.validate_book_name)
    book_id = ask("Book ID (letters, digits, hyphens; ISBN recommended)", validator.validate_book_id)
    author = ask("Author (1-20 characters)", validator.validate_author)
    category = ask("Category (optional, max 10)", validator.validate_category, optional=True)
    publisher = ask("Publisher (optional, max 30)", validator.validate_publisher, optional=True)
    publish_time = ask("Publication date YYYY-MM-DD (optional)",
                       validator.validate_optional_date, optional=True)
    stock = ask("Stock quantity (non-negative integer)", validator.validate_stock)
    ok, message = book_service.add_book(title, book_id, author, category or None,
                                        publisher or None, publish_time or None, int(stock))
    report(ok, message)


def update_book_action():
    book_id = ask("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        report(False, "Book not found.")
        return
    print("  Leave a field blank to keep the current value.")
    fields = [
        ("BookName", "Title", validator.validate_book_name),
        ("Auth", "Author", validator.validate_author),
        ("Category", "Category", validator.validate_category),
        ("Publisher", "Publisher", validator.validate_publisher),
        ("PublishTime", "Publication date", validator.validate_optional_date),
        ("NumStorage", "Stock quantity", validator.validate_stock),
    ]
    updates = {}
    for field, label, check in fields:
        current = book.get(field) or "-"
        raw = ask(f"{label} [{current}]", check, optional=True)
        if raw:
            updates[field] = raw
    if not updates:
        notice("No changes were entered.")
        return
    if not confirm("Save these changes?"):
        notice("Update cancelled.")
        return
    ok, message = book_service.update_book(book_id, updates)
    report(ok, message)


def delete_book_action():
    book_id = ask("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        report(False, "Book not found.")
        return
    print(f"  Title: {book['BookName']}    Author: {book['Auth']}    Stock: {book['NumStorage']}")
    if not confirm("Permanently delete this book record?"):
        notice("Deletion cancelled.")
        return
    ok, message = book_service.delete_book(book_id)
    report(ok, message)


def circulation_menu():
    run_menu("CIRCULATION MANAGEMENT", [
        ("1", "l", "Borrow a book for a user", borrow_for_user_action),
        ("2", "r", "Return a book for a user", return_for_user_action),
        ("3", "a", "View active loans (incl. overdue)", active_loans_action),
        ("4", "v", "View reservation queues", reservations_action),
        ("5", "y", "Query a user's circulation history", user_history_action),
    ], help_text=BORROW_HELP_TEXT)


BORROW_HELP_TEXT = """Circulation management:
  Borrow/return on behalf of a user uses the same business rules as the user menu.
  Overdue loans are those held longer than the loan period."""


def borrow_for_user_action():
    student_id = ask("Student ID", validator.validate_student_id)
    book_id = ask("Book ID", validator.validate_book_id)
    ok, message = borrow_service.borrow_book(student_id, book_id)
    report(ok, message)


def return_for_user_action():
    student_id = ask("Student ID", validator.validate_student_id)
    book_id = ask("Book ID", validator.validate_book_id)
    ok, message = borrow_service.return_book(student_id, book_id)
    report(ok, message)


def active_loans_action():
    rows = borrow_service.get_active_loans()
    rows = [dict(r, Overdue="YES" if r["overdue"] else "no") for r in rows]
    print_title("Active Loans")
    print_dict_table(["Student ID", "Book ID", "Title", "Borrowed", "Due", "Overdue"],
                     ["StudentId", "BookId", "BookName", "BorrowTime", "due_date", "Overdue"], rows)
    pause()


def reservations_action():
    rows = borrow_service.get_reservations()
    print_title("Reservation Queues")
    print_dict_table(["Book ID", "Title", "Queue no.", "Student ID", "Requested"],
                     ["BookId", "BookName", "BookingState", "StudentId", "BorrowTime"], rows)
    pause()


def user_history_action():
    student_id = ask("Student ID", validator.validate_student_id)
    show_circulation(student_id)


def statistics_menu():
    run_menu("SYSTEM STATISTICS", [
        ("1", "o", "Overview", overview_action),
        ("2", "l", "Low-stock books (stock < 3)", low_stock_action),
        ("3", "f", "Circulation frequency ranking", frequency_action),
        ("4", "c", "Generate statistical charts (PNG)", charts_action),
    ], help_text="Statistics: overview counts, low stock, circulation ranking and charts.")


def overview_action():
    summary = statistics_service.get_summary()
    print_title("System Overview")
    print_kv("Total books", summary["total_books"])
    print_kv("Total users", summary["total_users"])
    print_kv("Current loans", summary["active_loans"])
    print_kv("Current reservations", summary["active_reservations"])
    print_kv("Overdue loans", summary["overdue_loans"])
    pause()


def low_stock_action():
    rows = statistics_service.get_low_stock_books()
    print_title("Books with Insufficient Stock (stock < 3)")
    print_dict_table(["Book ID", "Title", "Current stock"], ["BookId", "BookName", "NumStorage"], rows)
    pause()


def frequency_action():
    rows = statistics_service.get_circulation_frequency()
    rows = [dict(r, Rank=i) for i, r in enumerate(rows, start=1)]
    print_title("Circulation Frequency (most borrowed first)")
    print_dict_table(["Rank", "Book ID", "Title", "Times"], ["Rank", "BookId", "BookName", "times"], rows)
    pause()


def charts_action():
    paths = statistics_service.generate_charts()
    if not paths:
        report(False, "No charts were generated (no data, or matplotlib is unavailable).")
        return
    print_title("Generated Charts")
    for path in paths:
        print(f"  {path}")
    report(True, f"{len(paths)} chart(s) saved to {FILE_PATHS['charts_dir']}")


def data_menu():
    run_menu("DATA MANAGEMENT AND BACKUP", [
        ("1", "e", "Export users (CSV or JSON)", export_users_action),
        ("2", "o", "Export books (JSON or CSV)", export_books_action),
        ("3", "i", "Import users (JSON or CSV)", import_users_action),
        ("4", "k", "Import books (JSON or CSV)", import_books_action),
        ("5", "p", "Create database backup now", backup_action),
        ("6", "z", "Restore database from backup", restore_action),
        ("7", "w", "View system log (last 20 lines)", view_log_action),
    ], help_text=("Data management: exports never include passwords. Imports accept .json or .csv. "
                  "Backups are stored in data/backup as library_backup_*.db."))


def _ask_output_path(name):
    default = os.path.join(FILE_PATHS["export_dir"], name)
    raw = ask(f"Output file path ending in .json or .csv [default: {default}]",
              _check_output_path, optional=True)
    return raw or default


def export_users_action():
    path = _ask_output_path("users.csv")
    ok, message = user_service.export_users(path)
    report(ok, message)


def export_books_action():
    path = _ask_output_path("books.json")
    ok, message = book_service.export_books(path)
    report(ok, message)


def import_users_action():
    path = ask("Path of the file to import (.json or .csv)", _check_input_path)
    ok, message = user_service.import_users(path)
    report(ok, message)


def import_books_action():
    path = ask("Path of the file to import (.json or .csv)", _check_input_path)
    ok, message = book_service.import_books(path)
    report(ok, message)


def backup_action():
    path = backup_service.backup_database()
    if path:
        report(True, f"Backup created: {path}")
    else:
        report(False, "Backup failed. See the system log for details.")


def restore_action():
    print_title("Restore Database")
    backups = backup_service.list_backups()
    if backups:
        print("  Available backups:")
        for item in backups:
            print(f"    - {item}")
    else:
        print("  No backups were found in data/backup.")
    path = ask("Full path of the backup file to restore (.db)", _check_backup_path)
    if not confirm("Restoring replaces the current database. Continue?"):
        notice("Restore cancelled.")
        return
    ok, message = backup_service.restore_database(path)
    report(ok, message)


def view_log_action():
    print_title("System Log (last 20 lines)")
    try:
        with open(FILE_PATHS["log_file"], "r", encoding="utf-8") as handle:
            lines = handle.readlines()[-20:]
        for line in lines:
            print("  " + line.rstrip())
    except FileNotFoundError:
        print("  Log file not found.")
    except OSError as exc:
        print(f"  Unable to read the log file: {exc}")
    pause()
