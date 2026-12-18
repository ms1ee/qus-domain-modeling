"""Multi-level command-line menus: main -> role menu -> submenus."""
import functools
import os
from dataclasses import dataclass
from typing import Callable, Optional

from cli import help_text
from cli.console import (CancelInput, ask, ask_password, ask_yes_no, confirm_action,
                         pause, print_result, print_table, print_title)
from config.database_mode import db_mode_manager
from config.settings import APP_NAME, APP_VERSION, MAX_BORROW_LIMIT
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_service import data_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import db_manager
from utils.logger import log_error, read_log_tail
from utils.validators import validator


@dataclass
class MenuItem:
    label: str
    shortcut: str
    handler: Callable[[], Optional[bool]]


# ----- decorators -------------------------------------------------------
def require_login(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_logged_in():
            print_result(False, "Please log in first.")
            return None
        return func(*args, **kwargs)
    return wrapper


def require_admin(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_admin():
            print_result(False, "Permission denied: administrator rights are required.")
            return None
        return func(*args, **kwargs)
    return wrapper


# ----- generic menu loop ------------------------------------------------
def run_menu(title, items, back_label="Back"):
    """Show a menu until the user goes back. Handlers may return True to leave."""
    while True:
        print_title(title)
        for number, item in enumerate(items, start=1):
            print(f"  [{number}] {item.label:<36} ({item.shortcut})")
        print(f"  [0] {back_label}")
        print("  [h] Help")
        choice = input("\nSelect an option: ").strip().lower()
        if not choice:
            continue
        if choice == "0":
            return
        if choice == "h":
            help_menu()
            continue
        selected = None
        for number, item in enumerate(items, start=1):
            if choice in (str(number), item.shortcut):
                selected = item
                break
        if selected is None:
            print("  ! Invalid option. Enter a number or a shortcut key shown in the menu.")
            continue
        try:
            leave = selected.handler()
        except CancelInput:
            print("  Operation cancelled.")
        except EOFError:
            raise
        except Exception as exc:  # keep the program running on unexpected errors
            log_error(f"menu:{selected.label}", repr(exc))
            print("  ! An unexpected error occurred. The operation was aborted; details were logged.")
        else:
            if leave:
                return
        pause()


def _student_id():
    return auth_service.current_user.student_id


def _current_name():
    user = auth_service.current_user
    return user.name if user else "-"


def _optional_update(label, validate):
    """Prompt for an optional field during an update: blank keeps, '-' clears (returns '')."""
    def checker(value):
        if value == "-":
            return True, ""
        return validate(value)
    raw = ask(label, validate=checker, optional=True)
    if not raw:
        return None
    if raw == "-":
        return ""
    return raw


def print_books(books):
    rows = [[b.book_id, b.title, b.author, b.category, b.publisher, b.publish_time,
             b.num_storage, b.num_can_borrow, b.num_booked] for b in books]
    print_table(["Book ID", "Title", "Author", "Category", "Publisher", "Published",
                 "Stock", "Available", "Reserved"], rows)


def _print_loans(loans, with_student=False):
    headers = ["Book ID", "Title", "Borrowed", "Due", "Status"]
    if with_student:
        headers.insert(0, "Student ID")
    rows = []
    for loan in loans:
        row = [loan["book_id"], loan["title"], loan["borrow_time"], loan["due_date"],
               "OVERDUE" if loan["overdue"] else "On loan"]
        if with_student:
            row.insert(0, loan["student_id"])
        rows.append(row)
    print_table(headers, rows)


# ----- main menu --------------------------------------------------------
def main_menu():
    items = [
        MenuItem("Login", "l", login_flow),
        MenuItem("Register new account", "n", register_flow),
        MenuItem("System information", "i", show_system_information),
        MenuItem("Help", "h", help_menu),
    ]
    run_menu(f"{APP_NAME} v{APP_VERSION} - Main Menu", items, back_label="Exit system")


def login_flow():
    print("  Enter your credentials (type /cancel to abort).")
    student_id = ask("Student ID", validate=validator.validate_student_id)
    password = ask_password("Password", confirm=False)
    ok, msg = auth_service.login(student_id, password)
    print_result(ok, msg)
    if not ok:
        return None
    try:
        if auth_service.is_admin():
            admin_menu(back_label="Logout")
        else:
            user_menu(back_label="Logout")
    finally:
        auth_service.logout()
        print("  You have logged out.")
    return None


def register_flow():
    print_title("New account registration")
    student_id = ask("Student ID (letters/digits, max 20)", validate=validator.validate_student_id)
    name = ask("Name (max 20 characters)", validate=validator.validate_name)
    password = ask_password("Password", validate=validator.validate_password)
    tel = ask("Contact phone or e-mail (optional)", validate=validator.validate_tel, optional=True)
    ok, msg = user_service.register_user(student_id, name, password, tel=tel or None)
    print_result(ok, msg)
    return None


def show_system_information():
    print_title("System information")
    print(f"  Application : {APP_NAME} v{APP_VERSION}")
    print(f"  DB mode     : {db_mode_manager.mode}")
    print(f"  DB file     : {db_manager.db_path}")
    status = "CONNECTED" if db_manager.test_connection() else "NOT AVAILABLE"
    print(f"  Connection  : {status}")
    print(f"  Log file    : {os.path.join(os.path.dirname(db_manager.db_path), '..', 'logs', 'system.log')}")
    print("  Table structure:")
    for table, columns in db_manager.describe_schema().items():
        print(f"    {table}:")
        for col in columns:
            print(f"      {col['name']:<14} {str(col.get('type') or ''):<14} "
                  f"{'PRIMARY KEY' if col.get('pk') else ''}")
    return None


# ----- help -------------------------------------------------------------
def help_menu():
    items = [
        MenuItem("Input format instructions", "f", help_text.print_input_formats),
        MenuItem("Function descriptions", "d", help_text.print_function_descriptions),
        MenuItem("Shortcut key prompts", "k", help_text.print_shortcut_keys),
    ]
    run_menu("Help", items, back_label="Back")


# ----- regular user menus -----------------------------------------------
def user_menu(back_label="Back"):
    items = [
        MenuItem("Borrow a book", "b", borrow_action),
        MenuItem("Return a book", "r", return_action),
        MenuItem("Reserve a book (queue)", "v", reserve_action),
        MenuItem("Query (search, status, records)", "q", query_menu),
    ]
    run_menu(f"Regular User Menu - {_current_name()}", items, back_label=back_label)


@require_login
def borrow_action():
    print(f"  Borrowing limit: up to {MAX_BORROW_LIMIT} books at a time.")
    book_id = ask("Book ID", validate=validator.validate_book_id)
    ok, msg = borrow_service.borrow_book(_student_id(), book_id)
    print_result(ok, msg)
    return None


@require_login
def return_action():
    loans = borrow_service.get_active_loans(_student_id())
    print("  Your current loans:")
    _print_loans(loans)
    book_id = ask("Book ID to return", validate=validator.validate_book_id)
    ok, msg = borrow_service.return_book(_student_id(), book_id)
    print_result(ok, msg)
    return None


@require_login
def reserve_action():
    print("  Reservations are possible only for books that are out of stock.")
    book_id = ask("Book ID to reserve", validate=validator.validate_book_id)
    ok, msg = borrow_service.reserve_book(_student_id(), book_id)
    print_result(ok, msg)
    return None


def query_menu():
    items = [
        MenuItem("Search books", "s", search_books_action),
        MenuItem("Book status", "t", book_status_action),
        MenuItem("My circulation records", "m", my_records_action),
    ]
    run_menu("Query Menu", items, back_label="Back")


def search_books_action():
    print("  Leave a field blank to skip that condition.")
    title = ask("Title keyword (fuzzy)", optional=True, max_length=30)
    author = ask("Author (exact)", optional=True, max_length=20)
    category = ask("Category (exact)", optional=True, max_length=10)
    book_id = ask("Book ID (exact)", optional=True, max_length=30)
    publisher = ask("Publisher (exact)", optional=True, max_length=30)
    books = book_service.search_books(title=title or None, author=author or None,
                                      category=category or None, book_id=book_id or None,
                                      publisher=publisher or None)
    print(f"  {len(books)} book(s) found.")
    print_books(books)
    return None


def book_status_action():
    book_id = ask("Book ID", validate=validator.validate_book_id)
    status = borrow_service.get_book_status(book_id)
    if status is None:
        print_result(False, f"Book '{book_id}' was not found or the query failed.")
        return None
    book = status["book"]
    print(f"  Title      : {book.title}")
    print(f"  Author     : {book.author}")
    print(f"  Category   : {book.category or '-'}    Publisher: {book.publisher or '-'}")
    print(f"  Published  : {book.publish_time or '-'}")
    print(f"  Copies     : total {book.num_storage}, available {book.num_can_borrow}, "
          f"on loan {book.num_storage - book.num_can_borrow}, reserved {book.num_booked}")
    print(f"  Times borrowed: {status['times_borrowed']}")
    print("  Current loans:")
    _print_loans(status["active_loans"], with_student=True)
    print("  Reservation queue:")
    print_table(["Queue", "Student ID", "Reserved on"],
                [[r["booking_state"], r["student_id"], r["borrow_time"]] for r in status["reservations"]])
    return None


@require_login
def my_records_action():
    sid = _student_id()
    loans = borrow_service.get_active_loans(sid)
    reservations = borrow_service.get_reservations(sid)
    history = borrow_service.get_history(sid)
    print_title(f"Circulation records for {sid}")
    print(f"  Borrowing limit used: {len(loans)}/{MAX_BORROW_LIMIT}")
    print("  [Currently borrowed]")
    _print_loans(loans)
    print("  [Reservation queue]")
    print_table(["Book ID", "Title", "Queue no.", "Reserved on"],
                [[r["book_id"], r["title"], r["booking_state"], r["borrow_time"]] for r in reservations])
    print("  [Past records]")
    print_table(["Book ID", "Title", "Borrowed", "Returned"],
                [[h["book_id"], h["title"], h["borrow_time"], h["return_time"]] for h in history])
    return None


# ----- administrator menus ----------------------------------------------
def admin_menu(back_label="Logout"):
    items = [
        MenuItem("User management", "u", user_management_menu),
        MenuItem("Book management", "k", book_management_menu),
        MenuItem("Circulation management", "c", circulation_management_menu),
        MenuItem("System statistics", "s", statistics_menu),
        MenuItem("Data import/export and backup", "d", data_management_menu),
        MenuItem("Regular user functions", "f", lambda: user_menu(back_label="Back")),
    ]
    run_menu(f"Administrator Menu - {_current_name()}", items, back_label=back_label)


def user_management_menu():
    items = [
        MenuItem("List all users", "l", list_users_action),
        MenuItem("Add user", "a", add_user_action),
        MenuItem("View user details", "v", view_user_action),
        MenuItem("Update user", "u", update_user_action),
        MenuItem("Delete user", "d", delete_user_action),
        MenuItem("Change permission level", "p", change_role_action),
    ]
    run_menu("User Management", items, back_label="Back")


@require_admin
def list_users_action():
    users = user_service.get_all_users()
    print_table(["Student ID", "Name", "Role", "Contact", "Created"],
                [[u.student_id, u.name, u.role_name, u.tel, u.create_time] for u in users])
    return None


@require_admin
def add_user_action():
    print_title("Add user")
    is_admin = ask_yes_no("Grant administrator rights to this account?")
    student_id = ask("Student ID (letters/digits, max 20)", validate=validator.validate_student_id)
    name = ask("Name (max 20 characters)", validate=validator.validate_name)
    password = ask_password("Initial password", validate=validator.validate_password)
    tel = ask("Contact phone or e-mail (optional)", validate=validator.validate_tel, optional=True)
    ok, msg = user_service.create_user(student_id, name, password, tel=tel or None, is_admin=is_admin)
    print_result(ok, msg)
    return None


@require_admin
def view_user_action():
    student_id = ask("Student ID", validate=validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_result(False, "User not found.")
        return None
    print(f"  Student ID : {user.student_id}")
    print(f"  Name       : {user.name}")
    print(f"  Role       : {user.role_name}")
    print(f"  Contact    : {user.tel or '-'}")
    print(f"  Created    : {user.create_time}")
    print(f"  Updated    : {user.update_time}")
    print(f"  Active loans: {len(borrow_service.get_active_loans(user.student_id))}")
    return None


@require_admin
def update_user_action():
    student_id = ask("Student ID to update", validate=validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_result(False, "User not found.")
        return None
    print(f"  Current: {user.name} | {user.role_name} | contact {user.tel or '-'}")
    print("  Leave a field blank to keep it; enter '-' to clear the contact.")
    name = ask("New name", validate=validator.validate_name, optional=True)
    password = ask_password("New password", validate=validator.validate_password,
                            confirm=True, optional=True)
    tel = _optional_update("New contact", validator.validate_tel)
    ok, msg = user_service.update_user(student_id, name=name or None,
                                       password=password or None, tel=tel)
    print_result(ok, msg)
    return None


@require_admin
def delete_user_action():
    student_id = ask("Student ID to delete", validate=validator.validate_student_id)
    if student_id == _student_id():
        print_result(False, "You cannot delete the account you are logged in with.")
        return None
    if user_service.get_user_by_id(student_id) is None:
        print_result(False, "User not found.")
        return None
    if not confirm_action(f"Delete user '{student_id}' and all of their circulation history?"):
        print("  Deletion cancelled.")
        return None
    ok, msg = user_service.delete_user(student_id)
    print_result(ok, msg)
    return None


@require_admin
def change_role_action():
    student_id = ask("Student ID", validate=validator.validate_student_id)
    if student_id == _student_id():
        print_result(False, "You cannot change your own permission level.")
        return None
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_result(False, "User not found.")
        return None
    print(f"  Current role: {user.role_name}")
    answer = ask("New role (1 = Administrator, 0 = Regular User)",
                 validate=lambda v: (v in ("0", "1"), "Enter 0 or 1."))
    ok, msg = user_service.set_user_role(student_id, answer == "1")
    print_result(ok, msg)
    return None


def book_management_menu():
    items = [
        MenuItem("List all books", "l", list_books_action),
        MenuItem("Add book", "a", add_book_action),
        MenuItem("Update book", "u", update_book_action),
        MenuItem("Delete book", "d", delete_book_action),
        MenuItem("Search books", "s", search_books_action),
        MenuItem("Book status", "t", book_status_action),
    ]
    run_menu("Book Management", items, back_label="Back")


@require_admin
def list_books_action():
    print_books(book_service.get_all_books())
    return None


@require_admin
def add_book_action():
    print_title("Add book")
    title = ask("Book title (max 30)", validate=validator.validate_book_title)
    book_id = ask("Book ID (ISBN recommended, max 30)", validate=validator.validate_book_id)
    author = ask("Author (max 20)", validate=validator.validate_author)
    category = ask("Category (optional, max 10)", validate=validator.validate_category, optional=True)
    publisher = ask("Publisher (optional, max 30)", validate=validator.validate_publisher, optional=True)
    publish_time = ask("Publication date YYYY-MM-DD (optional)", validate=validator.validate_date,
                       optional=True)
    stock = ask("Stock quantity (non-negative integer)", validate=validator.validate_stock)
    ok, msg = book_service.add_book(title, book_id, author, category or None, publisher or None,
                                    publish_time or None, int(stock))
    print_result(ok, msg)
    return None


@require_admin
def update_book_action():
    book_id = ask("Book ID to update", validate=validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_result(False, f"Book '{book_id}' was not found.")
        return None
    print(f"  Current: {book.title} | {book.author} | stock {book.num_storage} | "
          f"available {book.num_can_borrow}")
    print("  Leave a field blank to keep it; enter '-' to clear an optional field.")
    title = ask("New title", validate=validator.validate_book_title, optional=True)
    author = ask("New author", validate=validator.validate_author, optional=True)
    category = _optional_update("New category", validator.validate_category)
    publisher = _optional_update("New publisher", validator.validate_publisher)
    publish_time = _optional_update("New publication date (YYYY-MM-DD)", validator.validate_date)
    stock = ask("New stock quantity", validate=validator.validate_stock, optional=True)
    ok, msg = book_service.update_book(book_id, book_name=title or None, auth=author or None,
                                       category=category, publisher=publisher,
                                       publish_time=publish_time,
                                       num_storage=stock or None)
    print_result(ok, msg)
    return None


@require_admin
def delete_book_action():
    book_id = ask("Book ID to delete", validate=validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_result(False, f"Book '{book_id}' was not found.")
        return None
    if not confirm_action(f"Delete '{book.title}' ({book_id}) and its circulation records?"):
        print("  Deletion cancelled.")
        return None
    ok, msg = book_service.delete_book(book_id)
    print_result(ok, msg)
    return None


def circulation_management_menu():
    items = [
        MenuItem("Active loans (all users)", "a", all_loans_action),
        MenuItem("Overdue books", "o", overdue_action),
        MenuItem("Reservation queues", "q", reservation_queues_action),
        MenuItem("Return a book on behalf of a user", "r", return_for_user_action),
    ]
    run_menu("Circulation Management", items, back_label="Back")


@require_admin
def all_loans_action():
    _print_loans(borrow_service.get_active_loans(), with_student=True)
    return None


@require_admin
def overdue_action():
    loans = borrow_service.get_overdue_loans()
    print(f"  {len(loans)} overdue loan(s).")
    _print_loans(loans, with_student=True)
    return None


@require_admin
def reservation_queues_action():
    reservations = borrow_service.get_reservations()
    print_table(["Book ID", "Title", "Queue no.", "Student ID", "Reserved on"],
                [[r["book_id"], r["title"], r["booking_state"], r["student_id"], r["borrow_time"]]
                 for r in reservations])
    return None


@require_admin
def return_for_user_action():
    student_id = ask("Student ID", validate=validator.validate_student_id)
    book_id = ask("Book ID", validate=validator.validate_book_id)
    ok, msg = borrow_service.return_book(student_id, book_id)
    print_result(ok, msg)
    return None


def statistics_menu():
    items = [
        MenuItem("Overall summary", "s", summary_action),
        MenuItem("Books with insufficient stock", "l", low_stock_action),
        MenuItem("Circulation frequency ranking", "f", frequency_action),
        MenuItem("Generate statistical charts (PNG)", "c", charts_action),
    ]
    run_menu("System Statistics", items, back_label="Back")


@require_admin
def summary_action():
    summary = stats_service.get_summary()
    if not summary:
        print_result(False, "Statistics are unavailable right now.")
        return None
    print(f"  Total books          : {summary['total_books']}")
    print(f"  Total users          : {summary['total_users']}")
    print(f"  Current loans        : {summary['active_loans']}")
    print(f"  Current reservations : {summary['reservations']}")
    print(f"  Total copies         : {summary['total_copies']}")
    print(f"  Available copies     : {summary['available_copies']}")
    return None


@require_admin
def low_stock_action():
    rows = stats_service.get_low_stock_books()
    print("  Books with fewer than 3 copies in stock:")
    print_table(["Book ID", "Title", "Stock"], [[r["book_id"], r["title"], r["stock"]] for r in rows])
    return None


@require_admin
def frequency_action():
    rows = stats_service.get_circulation_frequency()
    print_table(["Rank", "Book ID", "Title", "Times circulated"],
                [[i, r["book_id"], r["title"], r["times"]] for i, r in enumerate(rows, start=1)])
    return None


@require_admin
def charts_action():
    paths = stats_service.generate_charts()
    if not paths:
        print_result(False, "No charts were generated (no data, or matplotlib is unavailable).")
        return None
    for path in paths:
        print(f"  Saved: {path}")
    print_result(True, f"{len(paths)} chart(s) saved to data/charts.")
    return None


def data_management_menu():
    items = [
        MenuItem("Export users to CSV", "e", export_users_action),
        MenuItem("Export books to JSON", "x", export_books_action),
        MenuItem("Import users (JSON/CSV)", "u", import_users_action),
        MenuItem("Import books (JSON/CSV)", "b", import_books_action),
        MenuItem("Back up database now", "k", backup_now_action),
        MenuItem("Restore database from backup", "r", restore_backup_action),
        MenuItem("View recent system log", "g", view_log_action),
    ]
    run_menu("Data Management", items, back_label="Back")


@require_admin
def export_users_action():
    path = data_service.export_users_csv()
    print_result(path is not None, f"Users exported to {path}" if path else
                 "Export failed. Check the log for details.")
    return None


@require_admin
def export_books_action():
    path = data_service.export_books_json()
    print_result(path is not None, f"Books exported to {path}" if path else
                 "Export failed. Check the log for details.")
    return None


@require_admin
def import_users_action():
    path = ask("Path to a .json or .csv user file", max_length=260)
    ok, msg = data_service.import_users(path)
    print_result(ok, msg)
    return None


@require_admin
def import_books_action():
    path = ask("Path to a .json or .csv book file", max_length=260)
    ok, msg = data_service.import_books(path)
    print_result(ok, msg)
    return None


@require_admin
def backup_now_action():
    path = backup_service.backup_database()
    print_result(path is not None, f"Backup created: {path}" if path else
                 "Backup failed. Check the log for details.")
    return None


@require_admin
def restore_backup_action():
    backups = backup_service.list_backups()
    if not backups:
        print_result(False, "No backup files were found in data/backup.")
        return None
    for index, path in enumerate(backups, start=1):
        print(f"  [{index}] {os.path.basename(path)}")
    raw = ask("Backup number to restore", max_length=5)
    if not raw.isdigit() or not 1 <= int(raw) <= len(backups):
        print_result(False, "Invalid backup number.")
        return None
    selected = backups[int(raw) - 1]
    if not confirm_action("Restore this backup? Current data will be replaced "
                          "(a safety backup is created first)."):
        print("  Restore cancelled.")
        return None
    ok = backup_service.restore_database(selected)
    print_result(ok, "Database restored from the selected backup." if ok else
                 "Restore failed. Check the log for details.")
    return None


@require_admin
def view_log_action():
    lines = read_log_tail(20)
    if lines is None:
        print_result(False, "The log file could not be read.")
        return None
    for line in lines:
        print(f"  {line}")
    return None
