"""Multi-level command-line menus: main -> administrator/user -> sub-menus."""
import os

from cli.console import (
    ask,
    ask_optional,
    ask_password,
    ask_path,
    ask_valid,
    confirm,
    pause,
    print_table,
    print_title,
)
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS, LOW_STOCK_THRESHOLD, LOAN_PERIOD_DAYS, MAX_BORROW_LIMIT
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.import_export_service import import_export_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.chart_generator import chart_generator  # noqa: F401  (ensures chart backend is ready)
from utils.database import TABLE_NAMES, db_manager
from utils.logger import log_error
from utils.validators import normalize, validator

USER_COLUMNS = [("StudentId", "Student ID"), ("Name", "Name"), ("IsAdmin", "Administrator"),
                ("tel", "Contact"), ("CreateTime", "Created")]
BOOK_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"),
                ("Category", "Category"), ("Publisher", "Publisher"), ("PublishTime", "Published"),
                ("NumStorage", "Total"), ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved")]
LOAN_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("StudentId", "Student ID"),
                ("BorrowTime", "Borrowed"), ("DueDate", "Due date"), ("Overdue", "Overdue")]
RESERVATION_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("StudentId", "Student ID"),
                       ("BookingState", "Queue no.")]
PAST_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
                ("ReturnTime", "Returned")]

HELP_INPUT_FORMATS = """
Input format instructions
  Student ID : 1-20 letters or digits only (no spaces or symbols).
  Name       : 1-20 characters, Chinese or English letters, spaces allowed.
  Password   : required, up to 64 characters; stored only as an MD5 hash.
  Contact    : optional, up to 30 characters (phone number or e-mail).
  Book ID    : 1-30 letters, digits or hyphens (ISBN recommended).
  Title      : 1-30 characters.   Author: 1-20 characters.
  Category   : optional, up to 10 characters.   Publisher: optional, up to 30.
  Dates      : YYYY-MM-DD (for example 2024-03-15).
  Quantities : non-negative whole numbers.
  File paths : JSON (.json) or CSV (.csv) files for batch import/export.
  Type 'cancel' at most prompts to abort the current operation.
"""

HELP_FUNCTIONS = f"""
Function descriptions
  Regular users : borrow books (limit {MAX_BORROW_LIMIT} at a time, {LOAN_PERIOD_DAYS}-day loan period),
                  return books, reserve books that are out of stock (queue number is shown),
                  cancel reservations, view borrowing history and search/query books.
  Administrators: user management (CRUD, roles), book management (CRUD, search, status),
                  circulation management (active/overdue loans, reservation queue, loans and
                  returns on behalf of users), system statistics (summary, low stock below
                  {LOW_STOCK_THRESHOLD} copies, circulation frequency, PNG charts), data import/export,
                  backup and restore.
  System        : automatic daily backups to data/backup, operation log in logs/system.log.
"""

HELP_SHORTCUTS = """
Shortcut keys
  Enter the menu number or the letter shown in brackets, then press Enter.
  0 or the exit shortcut (b in sub-menus, o to log out, q to exit the system) goes back.
  h opens the help information from any menu.
  'cancel' aborts the current prompt; Enter skips an optional field.
"""


# ---------- generic helpers ----------
def run_menu(title, items, exit_label="Back", exit_shortcut="b"):
    """Show a menu and dispatch choices. items: (number, shortcut, label, action)."""
    while True:
        print_title(title)
        for number, shortcut, label, _ in items:
            print(f"  {number}. {label}  [{shortcut}]")
        print(f"  0. {exit_label}  [{exit_shortcut}]")
        print("  h. Help information  [h]")
        choice = ask("Enter choice: ").lower()
        if choice in ("0", exit_shortcut):
            return
        if choice == "h":
            help_menu()
            continue
        matched = [item for item in items if choice in (item[0], item[1])]
        if not matched:
            print("Unknown option. Enter a number or a shortcut letter, or 'h' for help.")
            continue
        try:
            matched[0][3]()
        except (EOFError, KeyboardInterrupt):
            raise
        except Exception as exc:  # keep the program running on unexpected errors
            log_error("menu", f"{title}: {exc}")
            print("An unexpected error occurred. The operation was cancelled; the system is still running.")


def _show(result):
    ok, message = result
    print(("[OK] " if ok else "[FAILED] ") + message)


def _current_sid():
    return auth_service.current_user.student_id if auth_service.current_user else None


def _require_admin():
    if not auth_service.is_admin():
        print("Access denied: administrator privileges are required.")
        return False
    return True


def _collect(fields):
    """fields: (key, prompt, checker, optional). Returns dict, or None if cancelled."""
    result = {}
    for key, prompt, checker, optional in fields:
        value = ask_optional(prompt, checker) if optional else ask_valid(prompt, checker)
        if value is None:
            print("Operation cancelled.")
            return None
        result[key] = value
    return result


def _ask_confirmed_password():
    while True:
        first = ask_password("Password: ")
        ok, message = validator.validate_password(first)
        if not ok:
            print(f"Invalid input: {message}")
            continue
        second = ask_password("Confirm password: ")
        if first != second:
            print("Passwords do not match. Please try again.")
            continue
        return first


def _book_rows(books):
    return [book.to_dict() for book in books]


# ---------- main menu and session ----------
def main_menu():
    items = [
        ("1", "l", "User login", login_flow),
        ("2", "r", "User registration", register_flow),
        ("3", "i", "System information", system_info),
        ("4", "g", "Help information", help_menu),
    ]
    run_menu("Library Management System - Main Menu", items,
             exit_label="Exit system", exit_shortcut="q")


def login_flow():
    print_title("User Login")
    student_id = ask_valid("Student ID", validator.validate_student_id)
    if student_id is None:
        print("Login cancelled.")
        return
    password = ask_password("Password: ")
    ok, message = auth_service.login(student_id, password)
    print(message)
    if not ok:
        return
    try:
        if auth_service.current_user.is_admin_user:
            admin_menu()
        else:
            user_menu()
    finally:
        auth_service.logout()
        print("You have logged out.")


def register_flow():
    print_title("User Registration")
    fields = [
        ("student_id", "Student ID (letters/digits)", validator.validate_student_id, False),
        ("name", "Name", validator.validate_name, False),
        ("tel", "Contact phone/e-mail", lambda v: validator.validate_tel(v, required=False), True),
    ]
    data = _collect(fields)
    if data is None:
        return
    password = _ask_confirmed_password()
    _show(user_service.register_user(data["student_id"], data["name"], password, data["tel"] or None))


def system_info():
    print_title("System Information")
    print(f"Database mode : {db_mode_manager.current_mode}")
    print(f"Database file : {db_manager.db_path}")
    status = "OK" if db_manager.test_connection() else "FAILED"
    print(f"Connection    : {status}")
    print(f"Log file      : {FILE_PATHS['log_file']}")
    print(f"Charts folder : {FILE_PATHS['charts_dir']}")
    print(f"Backups       : {len(backup_service.list_backups())} file(s) in {FILE_PATHS['backup_dir']}")
    print(f"Logged in as  : {auth_service.current_user.student_id if auth_service.current_user else 'nobody'}")
    for table in TABLE_NAMES:
        print(f"\nTable '{table}':")
        columns = [{"name": c["name"], "type": c["type"], "pk": "Yes" if c.get("pk") else ""}
                   for c in db_manager.table_structure(table)]
        print_table(columns, [("name", "Column"), ("type", "Type"), ("pk", "Primary key")])
    pause()


def help_menu():
    items = [
        ("1", "i", "Input format instructions", lambda: print(HELP_INPUT_FORMATS)),
        ("2", "f", "Function descriptions", lambda: print(HELP_FUNCTIONS)),
        ("3", "k", "Shortcut keys", lambda: print(HELP_SHORTCUTS)),
    ]
    run_menu("Help Information", items)


# ---------- regular user menu ----------
def user_menu():
    sid = _current_sid()
    if sid is None:
        print("Please log in first.")
        return
    items = [
        ("1", "b", "Borrow a book", lambda: borrow_flow(sid)),
        ("2", "r", "Return a book", lambda: return_flow(sid)),
        ("3", "s", "Reserve a book (queue when out of stock)", lambda: reserve_flow(sid)),
        ("4", "c", "Cancel a reservation", lambda: cancel_reservation_flow(sid)),
        ("5", "m", "My borrowing history", lambda: history_flow(sid)),
        ("6", "f", "Search books", search_flow),
        ("7", "t", "Book status query", status_flow),
    ]
    run_menu(f"User Menu - {auth_service.current_user.name} ({sid})", items,
             exit_label="Logout", exit_shortcut="o")


def borrow_flow(student_id):
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    _show(borrow_service.borrow_book(student_id, book_id))


def return_flow(student_id):
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    _show(borrow_service.return_book(student_id, book_id))


def reserve_flow(student_id):
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    _show(borrow_service.reserve_book(student_id, book_id))


def cancel_reservation_flow(student_id):
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    _show(borrow_service.cancel_reservation(student_id, book_id))


def history_flow(student_id):
    history = borrow_service.get_user_history(student_id)
    print_title("Currently borrowed")
    print_table(history["current"], LOAN_COLUMNS)
    print_title("Reservations")
    print_table(history["reservations"], RESERVATION_COLUMNS)
    print_title("Past records")
    print_table(history["past"], PAST_COLUMNS)
    pause()


def search_flow():
    print_title("Book Search (leave a field empty to skip it)")
    title = ask_optional("Title keyword (fuzzy)", validator.validate_book_name)
    if title is None:
        return
    author = ask_optional("Author (exact)", validator.validate_author)
    if author is None:
        return
    category = ask_optional("Category (exact)", lambda v: validator.validate_category(v, required=False))
    if category is None:
        return
    publisher = ask_optional("Publisher (exact)", lambda v: validator.validate_publisher(v, required=False))
    if publisher is None:
        return
    book_id = ask_optional("Book ID (exact)", validator.validate_book_id)
    if book_id is None:
        return
    books = book_service.search_books(
        title=title or None, author=author or None, category=category or None,
        publisher=publisher or None, book_id=book_id or None)
    print_table(_book_rows(books), BOOK_COLUMNS)
    pause()


def status_flow():
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    status = borrow_service.get_book_status(book_id)
    if status is None:
        print("Book not found.")
        return
    book = status["book"]
    print_title(f"Book Status - {book.book_name}")
    print(f"Book ID   : {book.book_id}")
    print(f"Author    : {book.auth}")
    print(f"Category  : {book.category or ''}")
    print(f"Publisher : {book.publisher or ''}")
    print(f"Published : {book.publish_time or ''}")
    print(f"Total copies: {book.num_storage}   Available: {book.num_can_borrow}   "
          f"Reservations: {book.num_booked}")
    print("\nCurrent loans:")
    print_table(status["loans"], LOAN_COLUMNS)
    print("\nReservation queue:")
    print_table(status["reservations"], RESERVATION_COLUMNS)
    pause()


# ---------- administrator menu ----------
def admin_menu():
    if not _require_admin():
        return
    items = [
        ("1", "u", "User management", user_management_menu),
        ("2", "k", "Book management", book_management_menu),
        ("3", "c", "Circulation management", circulation_menu),
        ("4", "s", "System statistics", statistics_menu),
        ("5", "d", "Data export / import / backup", data_menu),
        ("6", "f", "Regular user functions", user_menu),
    ]
    run_menu(f"Administrator Menu - {auth_service.current_user.name}", items,
             exit_label="Logout", exit_shortcut="o")


def user_management_menu():
    if not _require_admin():
        return
    items = [
        ("1", "l", "List all users", list_users_flow),
        ("2", "v", "View user details", view_user_flow),
        ("3", "n", "Register new user", register_flow),
        ("4", "e", "Edit user information", edit_user_flow),
        ("5", "x", "Delete user", delete_user_flow),
        ("6", "p", "Change user permission", permission_flow),
    ]
    run_menu("User Management", items)


def list_users_flow():
    if not _require_admin():
        return
    print_table([u.to_dict() for u in user_service.get_all_users()], USER_COLUMNS)
    pause()


def view_user_flow():
    if not _require_admin():
        return
    sid = ask_valid("Student ID", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        return
    print_table([user.to_dict()], USER_COLUMNS)
    pause()


def edit_user_flow():
    if not _require_admin():
        return
    sid = ask_valid("Student ID to edit", validator.validate_student_id)
    if sid is None:
        return
    if user_service.get_user_by_id(sid) is None:
        print("User not found.")
        return
    print("Leave a field empty to keep its current value.")
    data = _collect([
        ("name", "New name", validator.validate_name, True),
        ("password", "New password", validator.validate_password, True),
        ("tel", "New contact", lambda v: validator.validate_tel(v), True),
    ])
    if data is None:
        return
    if not any(data.values()):
        print("No changes were provided.")
        return
    _show(user_service.update_user(sid, name=data["name"] or None,
                                   password=data["password"] or None, tel=data["tel"] or None))


def delete_user_flow():
    if not _require_admin():
        return
    sid = ask_valid("Student ID to delete", validator.validate_student_id)
    if sid is None:
        return
    if sid == _current_sid():
        print("You cannot delete your own account while logged in.")
        return
    if not confirm(f"Are you sure you want to delete user '{sid}'? This cannot be undone."):
        print("Deletion cancelled.")
        return
    _show(user_service.delete_user(sid))


def permission_flow():
    if not _require_admin():
        return
    sid = ask_valid("Student ID", validator.validate_student_id)
    if sid is None:
        return
    role = ask_valid("New role: 1 = administrator, 0 = regular user",
                     lambda v: (v in ("0", "1"), "Enter 0 or 1."))
    if role is None:
        return
    if not confirm(f"Change the role of user '{sid}'?"):
        print("Change cancelled.")
        return
    _show(user_service.set_permission(sid, role == "1"))


def book_management_menu():
    if not _require_admin():
        return
    items = [
        ("1", "l", "List all books", list_books_flow),
        ("2", "a", "Add a book", add_book_flow),
        ("3", "u", "Update book information", update_book_flow),
        ("4", "d", "Delete book", delete_book_flow),
        ("5", "f", "Search books", search_flow),
        ("6", "t", "Book status query", status_flow),
    ]
    run_menu("Book Management", items)


def list_books_flow():
    if not _require_admin():
        return
    print_table(_book_rows(book_service.get_all_books()), BOOK_COLUMNS)
    pause()


def add_book_flow():
    if not _require_admin():
        return
    data = _collect([
        ("title", "Book title", validator.validate_book_name, False),
        ("book_id", "Book ID / ISBN", validator.validate_book_id, False),
        ("author", "Author", validator.validate_author, False),
        ("category", "Category", lambda v: validator.validate_category(v, required=False), True),
        ("publisher", "Publisher", lambda v: validator.validate_publisher(v, required=False), True),
        ("publish_time", "Publication date (YYYY-MM-DD)",
         lambda v: validator.validate_date(v, required=False), True),
        ("stock", "Stock quantity", lambda v: validator.validate_non_negative_int(v, "Stock quantity"), False),
    ])
    if data is None:
        return
    _show(book_service.add_book(
        data["title"], data["book_id"], data["author"],
        data["category"] or None, data["publisher"] or None,
        data["publish_time"] or None, int(data["stock"])))


def update_book_flow():
    if not _require_admin():
        return
    bid = ask_valid("Book ID to update", validator.validate_book_id)
    if bid is None:
        return
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("Book not found.")
        return
    print_table([book.to_dict()], BOOK_COLUMNS)
    print("Leave a field empty to keep its current value.")
    data = _collect([
        ("book_name", "New title", validator.validate_book_name, True),
        ("auth", "New author", validator.validate_author, True),
        ("category", "New category", lambda v: validator.validate_category(v, required=False), True),
        ("publisher", "New publisher", lambda v: validator.validate_publisher(v, required=False), True),
        ("publish_time", "New publication date (YYYY-MM-DD)",
         lambda v: validator.validate_date(v, required=False), True),
        ("num_storage", "New total stock",
         lambda v: validator.validate_non_negative_int(v, "Stock quantity"), True),
    ])
    if data is None:
        return
    changes = {k: v for k, v in data.items() if v != ""}
    if not changes:
        print("No changes were provided.")
        return
    _show(book_service.update_book(bid, **changes))


def delete_book_flow():
    if not _require_admin():
        return
    bid = ask_valid("Book ID to delete", validator.validate_book_id)
    if bid is None:
        return
    if not confirm(f"Are you sure you want to delete book '{bid}'? Its history will be removed."):
        print("Deletion cancelled.")
        return
    _show(book_service.delete_book(bid))


def circulation_menu():
    if not _require_admin():
        return
    items = [
        ("1", "l", "List active loans", list_loans_flow),
        ("2", "v", "List overdue loans", overdue_loans_flow),
        ("3", "w", "Borrow a book for a user", borrow_for_user_flow),
        ("4", "r", "Return a book for a user", return_for_user_flow),
        ("5", "e", "View reservation queues", reservation_queue_flow),
    ]
    run_menu("Circulation Management", items)


def list_loans_flow():
    if not _require_admin():
        return
    print_table(borrow_service.get_all_loans(), LOAN_COLUMNS)
    pause()


def overdue_loans_flow():
    if not _require_admin():
        return
    print_table(borrow_service.get_all_loans(overdue_only=True), LOAN_COLUMNS)
    pause()


def borrow_for_user_flow():
    if not _require_admin():
        return
    sid = ask_valid("Student ID", validator.validate_student_id)
    if sid is not None:
        borrow_flow(sid)


def return_for_user_flow():
    if not _require_admin():
        return
    sid = ask_valid("Student ID", validator.validate_student_id)
    if sid is not None:
        return_flow(sid)


def reservation_queue_flow():
    if not _require_admin():
        return
    print_table(borrow_service.get_all_reservations(), RESERVATION_COLUMNS)
    pause()


def statistics_menu():
    if not _require_admin():
        return
    items = [
        ("1", "s", "Summary statistics", summary_flow),
        ("2", "l", "Low stock books", low_stock_flow),
        ("3", "f", "Circulation frequency", frequency_flow),
        ("4", "c", "Generate statistical charts", charts_flow),
    ]
    run_menu("System Statistics", items)


def summary_flow():
    if not _require_admin():
        return
    summary = stats_service.get_summary()
    print_title("Summary")
    print(f"Total books       : {summary['total_books']}")
    print(f"Total users       : {summary['total_users']}")
    print(f"Total copies      : {summary['total_copies']}")
    print(f"Available copies  : {summary['available_copies']}")
    print(f"Current loans     : {summary['active_loans']}")
    print(f"Reservations      : {summary['reservations']}")
    pause()


def low_stock_flow():
    if not _require_admin():
        return
    print_title(f"Books with stock below {LOW_STOCK_THRESHOLD}")
    print_table(stats_service.get_low_stock_books(),
                [("BookName", "Title"), ("NumCanBorrow", "Current stock"), ("NumStorage", "Total copies")])
    pause()


def frequency_flow():
    if not _require_admin():
        return
    print_title("Circulation frequency (most circulated first)")
    print_table(stats_service.get_circulation_frequency(),
                [("BookId", "Book ID"), ("BookName", "Title"), ("Times", "Times circulated")])
    pause()


def charts_flow():
    if not _require_admin():
        return
    paths = stats_service.generate_charts()
    if not paths:
        print("No charts were generated (no data or a chart error occurred; see logs/system.log).")
        return
    print("Charts saved:")
    for path in paths:
        print(f"  {path}")


def data_menu():
    if not _require_admin():
        return
    items = [
        ("1", "u", "Export users (CSV)", export_users_flow),
        ("2", "j", "Export books (JSON)", export_books_json_flow),
        ("3", "v", "Export books (CSV)", export_books_csv_flow),
        ("4", "i", "Import books (JSON/CSV)", import_books_flow),
        ("5", "p", "Import users (JSON/CSV)", import_users_flow),
        ("6", "k", "Back up database now", backup_flow),
        ("7", "r", "Restore database from backup", restore_flow),
        ("8", "b2", "List backup files", list_backups_flow),
    ]
    run_menu("Data Export / Import / Backup", items)


def export_users_flow():
    if not _require_admin():
        return
    path = import_export_service.export_users_csv()
    print(f"[OK] Users exported to {path}" if path else "[FAILED] User export failed; see logs/system.log.")


def export_books_json_flow():
    if not _require_admin():
        return
    path = import_export_service.export_books_json()
    print(f"[OK] Books exported to {path}" if path else "[FAILED] Book export failed; see logs/system.log.")


def export_books_csv_flow():
    if not _require_admin():
        return
    path = import_export_service.export_books_csv()
    print(f"[OK] Books exported to {path}" if path else "[FAILED] Book export failed; see logs/system.log.")


def import_books_flow():
    if not _require_admin():
        return
    path = ask_path("Path to the book file (.json or .csv)")
    if path is None:
        return
    _show(import_export_service.import_books(path))


def import_users_flow():
    if not _require_admin():
        return
    path = ask_path("Path to the user file (.json or .csv)")
    if path is None:
        return
    _show(import_export_service.import_users(path))


def backup_flow():
    if not _require_admin():
        return
    path = backup_service.backup_database()
    print(f"[OK] Backup created: {path}" if path else "[FAILED] Backup failed; see logs/system.log.")


def list_backups_flow():
    if not _require_admin():
        return
    backups = backup_service.list_backups()
    if not backups:
        print("No backup files found.")
        return
    for path in backups:
        print(f"  {os.path.basename(path)}")


def restore_flow():
    if not _require_admin():
        return
    backups = backup_service.list_backups()
    if not backups:
        print("No backup files found in data/backup.")
        return
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {os.path.basename(path)}")
    choice = ask_valid("Backup number to restore",
                       lambda v: (v.isdigit() and 1 <= int(v) <= len(backups),
                                  "Enter a valid backup number."))
    if choice is None:
        return
    if not confirm("Restoring overwrites the current database. Continue?"):
        print("Restore cancelled.")
        return
    ok = backup_service.restore_database(backups[int(choice) - 1])
    print("[OK] Database restored." if ok else "[FAILED] Restore failed; see logs/system.log.")
