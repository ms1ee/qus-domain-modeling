"""Multi-level command-line menus.

Administrator permissions are checked here before service methods are called.
"""
import os
from dataclasses import dataclass
from typing import Callable

from cli.console import (
    CancelOperation,
    InputAborted,
    confirm,
    pause,
    print_header,
    print_result,
    print_table,
    prompt,
    prompt_password,
    prompt_valid,
)
from config.database_mode import db_mode_manager
from config.settings import APP_VERSION, FILE_PATHS, LOW_STOCK_THRESHOLD, MAX_BORROW_ADMIN, MAX_BORROW_USER
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils import data_io
from utils.backup import backup_manager
from utils.database import TABLE_NAMES, db_manager
from utils.logger import log_error, read_logs
from utils.validators import validator


@dataclass
class MenuItem:
    label: str
    action: Callable[[], None]
    shortcut: str = ""


HELP_SECTIONS = {
    "formats": """
Input format instructions
  Student ID : 1-20 letters or digits. No spaces or special characters.
  Password   : 6-32 characters.
  Name       : 1-20 characters; Chinese characters, English letters, spaces, '.', '-', apostrophe.
  Contact    : optional; phone number (digits, spaces, '-', leading '+') or email address.
  Book ID    : 1-30 characters; letters, digits, '-', '_', '.'. ISBN recommended. Must be unique.
  Title      : 1-30 characters.   Author: 1-20 characters.
  Category   : optional, up to 10 characters.   Publisher: optional, up to 30 characters.
  Pub. date  : optional; YYYY-MM-DD and a real calendar date (e.g. 2023-02-28).
  Stock      : non-negative integer.
  Import files: JSON (a list of objects) or CSV (header row). Recognised keys:
                users -> StudentId, Name, Password (default 123456 if absent), IsAdmin, tel
                books -> BookId, BookName, Auth, Category, Publisher, PublishTime, NumStorage
  Type /cancel at any prompt to cancel the current operation.
""",
    "functions": f"""
Function descriptions
  Borrow     : borrow an available book (limit {MAX_BORROW_USER} for users, {MAX_BORROW_ADMIN} for administrators).
               Loan period is 30 days; overdue loans are flagged.
  Return     : return a book you borrowed; stock is restored automatically.
  Reserve    : queue for a book that is out of stock (queue size limited to the stock quantity).
  Query      : search books (fuzzy title, exact author/category/ID/publisher), book status, your records.
  Admin      : user management, book management (add/update/delete with confirmation, import/export),
               circulation management, statistics with PNG charts, data import/export, backup,
               restore and system logs.
  Low stock  : books with fewer than {LOW_STOCK_THRESHOLD} copies are listed in the statistics.
""",
    "shortcuts": """
Shortcut keys
  Type the menu number or the letter shown in brackets, e.g. 'b' to borrow.
  0  : go back to the previous menu (or log out / exit at the top level)
  ?  : show this help
  /cancel : cancel the current operation at any prompt
  Ctrl+C  : exit the program immediately
  Default administrator: student ID 'admin', password 'admin123' (change it after first login).
""",
}


def show_help(topic="formats"):
    print(HELP_SECTIONS.get(topic, HELP_SECTIONS["formats"]))


def _run_action(action):
    try:
        action()
    except CancelOperation:
        print("  Operation cancelled.")
    except InputAborted:
        raise
    except Exception as exc:  # keep the program running on unexpected errors
        log_error("menu_action", f"{type(exc).__name__}: {exc}")
        print_result(False, "An unexpected error occurred. The operation was aborted.")


def run_menu(title, items, back_label="Back to previous menu"):
    while True:
        try:
            print_header(title)
            for number, item in enumerate(items, start=1):
                shortcut = f"  [{item.shortcut}]" if item.shortcut else ""
                print(f"  {number}. {item.label}{shortcut}")
            print(f"  0. {back_label}")
            print("  ?. Help")
            choice = prompt("\nSelect an option: ").lower()
        except CancelOperation:
            return
        if choice == "0":
            return
        if choice == "?":
            show_help("shortcuts")
            continue
        selected = None
        if choice.isdigit():
            index = int(choice)
            if 1 <= index <= len(items):
                selected = items[index - 1]
        else:
            selected = next((item for item in items if item.shortcut == choice), None)
        if selected is None:
            print_result(False, "Invalid option. Please try again.")
            continue
        _run_action(selected.action)
        pause()


def _require_admin():
    if not auth_service.is_admin():
        print_result(False, "Permission denied: administrator privileges are required.")
        return False
    return True


def print_books(books):
    print_table(
        ["Book ID", "Title", "Author", "Category", "Publisher", "Pub. date", "Stock", "Available", "Reserved"],
        [
            [
                b.book_id,
                b.book_name,
                b.auth,
                b.category or "-",
                b.publisher or "-",
                b.publish_time or "-",
                b.num_storage,
                b.num_can_borrow,
                b.num_booked,
            ]
            for b in books
        ],
    )


# ---------------------------------------------------------------- main menu

def main_menu():
    items = [
        MenuItem("Log in", login_flow, "l"),
        MenuItem("Register a new account", register_flow, "r"),
        MenuItem("System information", system_info, "i"),
        MenuItem("Help", help_menu, "h"),
    ]
    run_menu("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", items, back_label="Exit system")


def login_flow():
    print_header("Log in")
    student_id = prompt("Student ID: ")
    password = prompt_password("Password")
    ok, message = auth_service.login(student_id, password)
    print_result(ok, message)
    if not ok:
        return
    try:
        if auth_service.is_admin():
            admin_menu()
        else:
            user_menu()
    finally:
        auth_service.logout()


def _prompt_new_password():
    while True:
        password = prompt_password("New password (6-32 characters)")
        ok, message = validator.validate_password(password)
        if not ok:
            print(f"  [X] {message}")
            continue
        confirmation = prompt_password("Confirm password")
        if confirmation != password:
            print("  [X] Passwords do not match. Please try again.")
            continue
        return password


def _prompt_optional_password():
    while True:
        password = prompt_password("New password (Enter to keep the current one)")
        if password == "":
            return None
        ok, message = validator.validate_password(password)
        if ok:
            return password
        print(f"  [X] {message}")


def register_flow(admin_mode=False):
    print_header("Create a new account" if admin_mode else "New account registration")
    student_id = prompt_valid("Student ID (1-20 letters/digits)", validator.validate_student_id)
    name = prompt_valid("Name (1-20 characters)", validator.validate_name)
    password = _prompt_new_password()
    tel = prompt_valid("Contact (phone or email)", validator.validate_tel, optional=True)
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    print_result(ok, message)
    if ok and admin_mode and confirm("Grant administrator privileges to this account?"):
        granted, granted_message = user_service.set_admin_flag(student_id, True)
        print_result(granted, granted_message)


def system_info():
    print_header("System information")
    print(f"  Application version : {APP_VERSION}")
    print(f"  Database mode       : {db_mode_manager.current_mode or 'sqlite'}")
    print(f"  Database file       : {db_manager.db_path}")
    print(f"  Log file            : {FILE_PATHS['log_file']}")
    print(f"  Charts directory    : {FILE_PATHS['charts_dir']}")
    print(f"  Backup directory    : {FILE_PATHS['backup_dir']}")
    print(f"  Borrow limits       : users {MAX_BORROW_USER}, administrators {MAX_BORROW_ADMIN}")
    print(f"  Current session     : {auth_service.current_user.name if auth_service.current_user else 'not logged in'}")
    for table in TABLE_NAMES:
        columns = db_manager.execute_query(f"PRAGMA table_info({table})")
        names = ", ".join(column["name"] for column in columns) or "(unavailable)"
        print(f"  Table '{table}': {names}")


def help_menu():
    items = [
        MenuItem("Input format instructions", lambda: show_help("formats"), "f"),
        MenuItem("Function descriptions", lambda: show_help("functions"), "d"),
        MenuItem("Shortcut keys", lambda: show_help("shortcuts"), "k"),
    ]
    run_menu("HELP", items, back_label="Back to main menu")


# ---------------------------------------------------------------- regular user

def user_menu(back_label="Log out"):
    user = auth_service.current_user
    if user is None:
        print_result(False, "Authentication required. Please log in first.")
        return
    items = [
        MenuItem("Borrow a book", borrow_flow, "b"),
        MenuItem("Return a book", return_flow, "t"),
        MenuItem("Reserve / cancel reservation", reserve_menu, "v"),
        MenuItem("Query books and my records", query_menu, "q"),
    ]
    run_menu(f"USER MENU - {user.name} ({user.student_id})", items, back_label=back_label)


def borrow_flow():
    print_header("Borrow a book")
    book_id = prompt_valid("Book ID", validator.validate_book_id)
    ok, message = borrow_service.borrow_book(auth_service.current_user_id, book_id)
    print_result(ok, message)


def return_flow():
    print_header("Return a book")
    book_id = prompt_valid("Book ID", validator.validate_book_id)
    ok, message = borrow_service.return_book(auth_service.current_user_id, book_id)
    print_result(ok, message)


def reserve_menu():
    items = [
        MenuItem("Reserve an out-of-stock book", reserve_flow, "r"),
        MenuItem("Cancel my reservation", cancel_reservation_flow, "c"),
    ]
    run_menu("RESERVATIONS", items)


def reserve_flow():
    print_header("Reserve a book")
    book_id = prompt_valid("Book ID", validator.validate_book_id)
    ok, message = borrow_service.reserve_book(auth_service.current_user_id, book_id)
    print_result(ok, message)


def cancel_reservation_flow():
    print_header("Cancel a reservation")
    book_id = prompt_valid("Book ID", validator.validate_book_id)
    ok, message = borrow_service.cancel_reservation(auth_service.current_user_id, book_id)
    print_result(ok, message)


def query_menu():
    items = [
        MenuItem("Search books", search_flow, "s"),
        MenuItem("Book status and circulation", status_flow, "t"),
        MenuItem("My circulation records", records_flow, "m"),
    ]
    run_menu("QUERY", items)


def search_flow():
    print_header("Book search (leave a field empty to skip it)")
    title = prompt("Title keyword (fuzzy match): ")
    author = prompt("Author (exact match): ")
    category = prompt("Category (exact match): ")
    book_id = prompt("Book ID (exact match): ")
    publisher = prompt("Publisher (exact match): ")
    books = book_service.search_books(
        title=title, author=author, category=category, book_id=book_id, publisher=publisher
    )
    print(f"\n  {len(books)} book(s) found.")
    print_books(books)


def status_flow():
    print_header("Book status")
    book_id = prompt_valid("Book ID", validator.validate_book_id)
    status = borrow_service.get_book_status(book_id)
    if status is None:
        print_result(False, f"Book '{book_id}' was not found.")
        return
    book = status["book"]
    print(f"  Title      : {book.book_name}")
    print(f"  Author     : {book.auth}")
    print(f"  Category   : {book.category or '-'}")
    print(f"  Publisher  : {book.publisher or '-'}")
    print(f"  Pub. date  : {book.publish_time or '-'}")
    print(f"  Stock      : {book.num_storage}  Available: {book.num_can_borrow}  On loan: {book.on_loan}  Reserved: {book.num_booked}")
    print("\n  Current borrowers:")
    print_table(
        ["Student ID", "Name", "Borrowed", "Due", "Status"],
        [
            [b["student_id"], b["name"], b["borrow_time"], b["due_date"], "OVERDUE" if b["overdue"] else "On loan"]
            for b in status["borrowers"]
        ],
    )
    print("\n  Reservation queue:")
    print_table(
        ["Queue", "Student ID", "Name"],
        [[q["queue_number"], q["student_id"], q["name"]] for q in status["queue"]],
    )


def records_flow():
    user = auth_service.current_user
    if user is None:
        print_result(False, "Authentication required. Please log in first.")
        return
    records = borrow_service.get_user_records(user.student_id)
    print_header("Currently borrowed")
    print_table(
        ["Book ID", "Title", "Borrowed", "Due", "Status"],
        [
            [r["book_id"], r["title"], r["borrow_time"], r["due_date"], "OVERDUE" if r["overdue"] else "On loan"]
            for r in records["borrowed"]
        ],
    )
    print_header("Reservations")
    print_table(
        ["Book ID", "Title", "Queue number"],
        [[r["book_id"], r["title"], r["queue_number"]] for r in records["reservations"]],
    )
    print_header("Past records (returned)")
    print_table(
        ["Book ID", "Title", "Borrowed", "Returned"],
        [[r["book_id"], r["title"], r["borrow_time"], r["return_time"] or "-"] for r in records["history"]],
    )


# ---------------------------------------------------------------- administrator

def admin_menu():
    if not _require_admin():
        return
    user = auth_service.current_user
    items = [
        MenuItem("User management", user_management_menu, "u"),
        MenuItem("Book management", book_management_menu, "k"),
        MenuItem("Circulation management", circulation_menu, "c"),
        MenuItem("System statistics and charts", stats_menu, "s"),
        MenuItem("Data import/export, backup and logs", data_tools_menu, "d"),
        MenuItem("Regular user functions", lambda: user_menu(back_label="Back to administrator menu"), "r"),
    ]
    run_menu(f"ADMINISTRATOR MENU - {user.name} ({user.student_id})", items, back_label="Log out")


def user_management_menu():
    if not _require_admin():
        return
    items = [
        MenuItem("Register a new user", lambda: register_flow(admin_mode=True), "a"),
        MenuItem("List all users", list_users_flow, "l"),
        MenuItem("View user details", view_user_flow, "v"),
        MenuItem("Update user information / password", update_user_flow, "u"),
        MenuItem("Delete user", delete_user_flow, "d"),
        MenuItem("Change user role (permissions)", change_role_flow, "p"),
    ]
    run_menu("USER MANAGEMENT", items)


def list_users_flow():
    if not _require_admin():
        return
    users = user_service.get_all_users()
    print_table(
        ["Student ID", "Name", "Role", "Contact", "Created"],
        [[u.student_id, u.name, u.role_name, u.tel or "-", u.create_time or "-"] for u in users],
    )


def view_user_flow():
    if not _require_admin():
        return
    sid = prompt_valid("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_result(False, "User not found.")
        return
    records = borrow_service.get_user_records(sid)
    print(f"  Student ID : {user.student_id}")
    print(f"  Name       : {user.name}")
    print(f"  Role       : {user.role_name}")
    print(f"  Contact    : {user.tel or '-'}")
    print(f"  Created    : {user.create_time or '-'}")
    print(f"  Borrowed   : {len(records['borrowed'])}  Reservations: {len(records['reservations'])}  History: {len(records['history'])}")


def update_user_flow():
    if not _require_admin():
        return
    sid = prompt_valid("Student ID of the user to update", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_result(False, "User not found.")
        return
    print(f"  Current: name={user.name}, contact={user.tel or '-'}, role={user.role_name}")
    name = prompt_valid("New name", validator.validate_name, optional=True) or None
    tel = prompt_valid("New contact", validator.validate_tel, optional=True) or None
    password = _prompt_optional_password()
    if name is None and tel is None and password is None:
        print_result(False, "No changes were entered.")
        return
    ok, message = user_service.update_user(sid, name=name, password=password, tel=tel)
    print_result(ok, message)


def delete_user_flow():
    if not _require_admin():
        return
    sid = prompt_valid("Student ID of the user to delete", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_result(False, "User not found.")
        return
    if not confirm(f"Delete user '{sid}' ({user.name})? This cannot be undone."):
        print_result(False, "Deletion cancelled.")
        return
    ok, message = user_service.delete_user(sid)
    print_result(ok, message)


def change_role_flow():
    if not _require_admin():
        return
    sid = prompt_valid("Student ID of the user", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_result(False, "User not found.")
        return
    print(f"  Current role: {user.role_name}")
    make_admin = confirm(f"Set '{sid}' as an administrator? (answer 'no' to make a regular user)")
    ok, message = user_service.set_admin_flag(sid, make_admin)
    print_result(ok, message)


def book_management_menu():
    if not _require_admin():
        return
    items = [
        MenuItem("Add a book", add_book_flow, "a"),
        MenuItem("Update book information", update_book_flow, "u"),
        MenuItem("Delete a book", delete_book_flow, "d"),
        MenuItem("Search books", search_flow, "s"),
        MenuItem("Book status and circulation", status_flow, "t"),
        MenuItem("List all books", list_books_flow, "l"),
        MenuItem("Import books (JSON/CSV)", import_books_flow, "i"),
        MenuItem("Export books (JSON)", export_books_flow, "x"),
    ]
    run_menu("BOOK MANAGEMENT", items)


def add_book_flow():
    if not _require_admin():
        return
    print_header("Add a new book")
    book_id = prompt_valid("Book ID (unique, 1-30 characters)", validator.validate_book_id)
    if book_service.get_book_by_id(book_id) is not None:
        print_result(False, f"Book ID '{book_id}' already exists.")
        return
    title = prompt_valid("Title (1-30 characters)", validator.validate_book_name)
    author = prompt_valid("Author (1-20 characters)", validator.validate_author)
    category = prompt_valid("Category (up to 10 characters)", validator.validate_category, optional=True)
    publisher = prompt_valid("Publisher (up to 30 characters)", validator.validate_publisher, optional=True)
    publish_time = prompt_valid("Publication date (YYYY-MM-DD)", validator.validate_optional_date, optional=True)
    stock = prompt_valid("Stock quantity (non-negative integer)", validator.validate_stock)
    ok, message = book_service.add_book(
        title, book_id, author, category or None, publisher or None, publish_time or None, stock
    )
    print_result(ok, message)


def update_book_flow():
    if not _require_admin():
        return
    book_id = prompt_valid("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_result(False, f"Book '{book_id}' was not found.")
        return
    print(f"  Current: title={book.book_name}, author={book.auth}, category={book.category or '-'}, "
          f"publisher={book.publisher or '-'}, date={book.publish_time or '-'}, stock={book.num_storage}")
    changes = {}
    value = prompt_valid("New title", validator.validate_book_name, optional=True)
    if value:
        changes["book_name"] = value
    value = prompt_valid("New author", validator.validate_author, optional=True)
    if value:
        changes["auth"] = value
    value = prompt_valid("New category", validator.validate_category, optional=True)
    if value:
        changes["category"] = value
    value = prompt_valid("New publisher", validator.validate_publisher, optional=True)
    if value:
        changes["publisher"] = value
    value = prompt_valid("New publication date (YYYY-MM-DD)", validator.validate_optional_date, optional=True)
    if value:
        changes["publish_time"] = value
    value = prompt_valid("New stock quantity", validator.validate_stock, optional=True)
    if value:
        changes["num_storage"] = value
    if not changes:
        print_result(False, "No changes were entered.")
        return
    ok, message = book_service.update_book(book_id, **changes)
    print_result(ok, message)


def delete_book_flow():
    if not _require_admin():
        return
    book_id = prompt_valid("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_result(False, f"Book '{book_id}' was not found.")
        return
    if not confirm(f"Delete book '{book.book_name}' (ID {book_id})? This cannot be undone."):
        print_result(False, "Deletion cancelled.")
        return
    ok, message = book_service.delete_book(book_id)
    print_result(ok, message)


def list_books_flow():
    if not _require_admin():
        return
    print_books(book_service.get_all_books())


def import_books_flow():
    if not _require_admin():
        return
    path = prompt("Path to a JSON or CSV file: ")
    result = data_io.import_books(path)
    if result is None:
        print_result(False, "Could not read the file. Check the path, permissions and format (.json or .csv).")
        return
    imported, errors = result
    print_result(True, f"Imported {imported} book(s); {len(errors)} record(s) skipped.")
    for error in errors[:10]:
        print(f"    - {error}")


def export_books_flow():
    if not _require_admin():
        return
    path = data_io.export_books_json()
    if path:
        print_result(True, f"Books exported to {path}")
    else:
        print_result(False, "Export failed. See the system log for details.")


def circulation_menu():
    if not _require_admin():
        return
    items = [
        MenuItem("List active loans", lambda: active_loans_flow(False), "l"),
        MenuItem("List overdue loans", lambda: active_loans_flow(True), "o"),
        MenuItem("Reservation queues", reservations_flow, "q"),
        MenuItem("Process a return for a reader", force_return_flow, "f"),
    ]
    run_menu("CIRCULATION MANAGEMENT", items)


def active_loans_flow(overdue_only=False):
    if not _require_admin():
        return
    loans = borrow_service.get_active_loans()
    if overdue_only:
        loans = [loan for loan in loans if loan["overdue"]]
    print_table(
        ["Student ID", "Name", "Book ID", "Title", "Borrowed", "Due", "Status"],
        [
            [l["student_id"], l["name"], l["book_id"], l["title"], l["borrow_time"], l["due_date"],
             "OVERDUE" if l["overdue"] else "On loan"]
            for l in loans
        ],
    )


def reservations_flow():
    if not _require_admin():
        return
    rows = borrow_service.get_reservations()
    print_table(
        ["Book ID", "Title", "Queue", "Student ID", "Name"],
        [[r["book_id"], r["title"], r["queue_number"], r["student_id"], r["name"]] for r in rows],
    )


def force_return_flow():
    if not _require_admin():
        return
    sid = prompt_valid("Reader's student ID", validator.validate_student_id)
    bid = prompt_valid("Book ID", validator.validate_book_id)
    ok, message = borrow_service.return_book(sid, bid)
    print_result(ok, message)


def stats_menu():
    if not _require_admin():
        return
    items = [
        MenuItem("Statistics summary and low-stock books", summary_flow, "s"),
        MenuItem("Generate statistical charts (PNG)", charts_flow, "c"),
        MenuItem("Circulation frequency ranking", frequency_flow, "f"),
    ]
    run_menu("SYSTEM STATISTICS", items)


def summary_flow():
    if not _require_admin():
        return
    summary = stats_service.get_summary()
    print_header("System statistics")
    print(f"  Total books (titles)   : {summary['total_books']}")
    print(f"  Total copies in stock  : {summary['total_copies']}")
    print(f"  Total users            : {summary['total_users']}")
    print(f"  Current loans          : {summary['active_loans']}")
    print(f"  Overdue loans          : {summary['overdue_loans']}")
    print(f"  Current reservations   : {summary['reservations']}")
    print(f"\n  Books with insufficient stock (fewer than {LOW_STOCK_THRESHOLD} copies):")
    print_table(
        ["Book ID", "Title", "Current stock"],
        [[r["book_id"], r["title"], r["stock"]] for r in stats_service.get_low_stock_books()],
    )


def charts_flow():
    if not _require_admin():
        return
    paths = stats_service.generate_charts()
    if not paths:
        print_result(False, "No charts were generated (no data, or matplotlib is unavailable).")
        return
    for path in paths:
        print(f"  Saved: {path}")
    print_result(True, f"{len(paths)} chart(s) saved to {FILE_PATHS['charts_dir']}")


def frequency_flow():
    if not _require_admin():
        return
    rows = stats_service.get_circulation_frequency()
    print_table(
        ["Rank", "Book ID", "Title", "Times borrowed"],
        [[index, r["book_id"], r["title"], r["times"]] for index, r in enumerate(rows, start=1)],
    )


def data_tools_menu():
    if not _require_admin():
        return
    items = [
        MenuItem("Export user data (CSV)", export_users_flow, "e"),
        MenuItem("Import users (JSON/CSV)", import_users_flow, "i"),
        MenuItem("Create database backup now", backup_flow, "b"),
        MenuItem("Restore database from backup", restore_flow, "r"),
        MenuItem("View system log", logs_flow, "g"),
    ]
    run_menu("DATA AND SYSTEM TOOLS", items)


def export_users_flow():
    if not _require_admin():
        return
    path = data_io.export_users_csv()
    if path:
        print_result(True, f"Users exported to {path}")
    else:
        print_result(False, "Export failed. See the system log for details.")


def import_users_flow():
    if not _require_admin():
        return
    path = prompt("Path to a JSON or CSV file: ")
    result = data_io.import_users(path)
    if result is None:
        print_result(False, "Could not read the file. Check the path, permissions and format (.json or .csv).")
        return
    imported, errors = result
    print_result(True, f"Imported {imported} user(s); {len(errors)} record(s) skipped.")
    for error in errors[:10]:
        print(f"    - {error}")


def backup_flow():
    if not _require_admin():
        return
    path = backup_manager.create_backup(auth_service.current_user_id)
    if path:
        print_result(True, f"Backup created: {path}")
    else:
        print_result(False, "Backup failed. See the system log for details.")


def restore_flow():
    if not _require_admin():
        return
    backups = backup_manager.list_backups()
    if not backups:
        print_result(False, f"No backup files found in {FILE_PATHS['backup_dir']}.")
        return
    print_table(["No.", "Backup file"], [[index, os.path.basename(p)] for index, p in enumerate(backups, start=1)])
    raw = prompt("Backup number to restore: ")
    if not raw.isdigit() or not 1 <= int(raw) <= len(backups):
        print_result(False, "Invalid backup number.")
        return
    selected = backups[int(raw) - 1]
    if not confirm("Restoring overwrites the current database. Continue?"):
        print_result(False, "Restore cancelled.")
        return
    ok = backup_manager.restore_backup(selected)
    print_result(ok, "Database restored successfully." if ok else "Restore failed. See the system log for details.")


def logs_flow():
    if not _require_admin():
        return
    lines = read_logs(30)
    if lines is None:
        print_result(False, "Could not read the log file (I/O or permission error).")
        return
    if not lines:
        print("  No log entries yet.")
        return
    for line in lines:
        print("  " + line)
