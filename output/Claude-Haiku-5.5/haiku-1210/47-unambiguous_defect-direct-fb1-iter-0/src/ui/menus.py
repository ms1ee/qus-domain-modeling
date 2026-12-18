"""Command-line menus for all roles (main, user, administrator and sub-menus)."""

import functools
import os

from config.settings import (
    APP_NAME,
    APP_VERSION,
    BORROW_LIMIT_ADMIN,
    BORROW_LIMIT_USER,
    FILE_PATHS,
    LOAN_PERIOD_DAYS,
    LOW_STOCK_THRESHOLD,
)
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui.console import (
    ask,
    ask_int,
    ask_secret,
    ask_valid,
    confirm,
    print_details,
    print_header,
    print_table,
    run_menu,
)
from utils.chart_generator import chart_generator
from utils.database import db_manager, describe_tables
from utils.logger import log_operation, read_recent_logs
from utils.validators import validator

BOOK_COLUMNS = ["BookId", "BookName", "Auth", "Category", "Publisher", "PublishTime",
                "NumStorage", "NumCanBorrow", "NumBookinged"]
USER_COLUMNS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]
LOAN_COLUMNS = ["StudentId", "Name", "BookId", "BookName", "BorrowTime", "DueDate", "Overdue"]


# ----- helpers ---------------------------------------------------------------
def _current_user():
    return auth_service.current_user or {}


def _current_id():
    return _current_user().get("StudentId", "-")


def _report(ok, message):
    print(("  [OK] " if ok else "  [FAILED] ") + str(message))


def _collect(specs):
    """specs: list of (key, prompt, validator, allow_empty, secret). Returns dict or None."""
    values = {}
    for key, prompt, validate, allow_empty, secret in specs:
        value = ask_valid(prompt, validate, allow_empty=allow_empty, secret=secret)
        if value is None:
            return None
        values[key] = value
    return values


def _prepare_loans(loans):
    prepared = []
    for loan in loans:
        item = dict(loan)
        item["Overdue"] = "YES" if loan.get("Overdue") else "no"
        prepared.append(item)
    return prepared


def _validate_path(value):
    if not str(value).strip():
        return False, "File path cannot be empty."
    return True, ""


def login_required(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_logged_in():
            print("  ! You must log in first.")
            return None
        return func(*args, **kwargs)
    return wrapper


def admin_only(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_admin():
            print("  ! Permission denied: administrator rights are required.")
            log_operation("ACCESS_DENIED", _current_id(), func.__name__)
            return None
        return func(*args, **kwargs)
    return wrapper


def _menu(title, items, back_label="Back"):
    return run_menu(title, items, back_label=back_label, help_callback=help_menu)


def _target_student():
    """Student whose record a circulation action applies to. Admins may act for others."""
    user = _current_user()
    if not auth_service.is_admin():
        return user.get("StudentId")
    raw = ask_valid(f"Student ID of the borrower (Enter = {user.get('StudentId')})",
                    validator.validate_student_id, allow_empty=True)
    if raw is None:
        return None
    return raw or user.get("StudentId")


# ----- main menu -------------------------------------------------------------
def main_menu():
    items = [
        ("l", "Login", login_flow),
        ("r", "Register new account", register_flow),
        ("i", "System information", system_information),
        ("g", "Help information", help_menu),
    ]
    _menu("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", items, back_label="Exit system")


def login_flow():
    print_header("LOGIN")
    sid = ask_valid("Student ID", validator.validate_student_id)
    if sid is None:
        return
    password = ask_secret("Password (or '!' to cancel): ")
    if password == "!":
        return
    ok, message = auth_service.login(sid, password)
    print(f"  {message}")
    if not ok:
        return
    try:
        if auth_service.is_admin():
            admin_menu()
        else:
            user_menu()
    finally:
        auth_service.logout()
        print("  You have logged out.")


def register_flow():
    print_header("USER REGISTRATION")
    sid = ask_valid("Student ID (4-12 letters/digits)", validator.validate_student_id)
    if sid is None:
        return
    name = ask_valid("Name", validator.validate_name)
    if name is None:
        return
    password = ask_valid("Password (6-20 characters, no spaces)", validator.validate_password, secret=True)
    if password is None:
        return
    confirm_pwd = ask_secret("Confirm password: ")
    if confirm_pwd != password:
        print("  ! Passwords do not match. Registration cancelled.")
        return
    tel = ask_valid("Contact phone/email (optional)", validator.validate_contact, allow_empty=True)
    if tel is None:
        return
    _report(*user_service.register_user(sid, name, password, tel or None))


def system_information():
    print_header("SYSTEM INFORMATION")
    print(f"  Application     : {APP_NAME} v{APP_VERSION}")
    print("  Database mode   : SQLite")
    print(f"  Database file   : {db_manager.db_path}")
    connected = db_manager.test_connection()
    print(f"  Connection      : {'OK' if connected else 'FAILED'}")
    if connected:
        try:
            for table, columns in describe_tables().items():
                print(f"  Table '{table}':")
                for col in columns:
                    flag = " (PK)" if col.get("pk") else ""
                    print(f"      - {col['name']:<16} {str(col.get('type') or ''):<12}{flag}")
        except Exception as exc:  # display only; never crash the menu
            print(f"  Could not read table structure: {exc}")
    print(f"  Log file        : {FILE_PATHS['log_file']}")
    print(f"  Charts folder   : {FILE_PATHS['charts_dir']}")
    print(f"  Backup folder   : {FILE_PATHS['backup_dir']} ({len(backup_service.list_backups())} backup(s))")
    print(f"  Loan period     : {LOAN_PERIOD_DAYS} days; limits: users {BORROW_LIMIT_USER}, "
          f"administrators {BORROW_LIMIT_ADMIN}")
    print("  Recent log entries:")
    lines = read_recent_logs(5)
    if lines is None:
        print("      (log file could not be read)")
    elif not lines:
        print("      (no entries yet)")
    for line in lines or []:
        print(f"      {line}")
    ask("\n  Press Enter to continue...")


# ----- help ------------------------------------------------------------------
def _show_text(title, lines):
    print_header(title)
    for line in lines:
        print(f"  {line}")
    ask("\n  Press Enter to continue...")


def show_input_help():
    _show_text("HELP - INPUT FORMATS", [
        "Student ID : 4-12 letters or digits, no spaces or symbols (e.g. 2023001).",
        "Password   : 6-20 characters, no spaces. Typed input is hidden.",
        "Name       : 1-20 characters; Chinese or English letters, spaces, . ' -",
        "Contact    : optional phone (e.g. +86 13800000000) or email address.",
        "Book ID    : 1-30 letters, digits or hyphens (ISBN recommended).",
        "Title/Author/Publisher : 1-30 / 1-20 / 1-30 characters, no control symbols.",
        "Category   : optional, up to 10 characters.",
        "Date       : YYYY-MM-DD (e.g. 2024-09-01); impossible dates are rejected.",
        "Stock      : whole number, 0 or greater.",
        "Confirmation prompts accept y or n.",
    ])


def show_function_help():
    _show_text("HELP - FUNCTION DESCRIPTIONS", [
        "Login / Register : access your account or create a regular user account.",
        "Borrow           : borrow an available book (limits and duplicate checks apply).",
        "Return           : return a book you have on loan; the reservation queue is updated.",
        "Reserve          : join the queue for a book that is out of stock.",
        "My records       : current loans (with due dates), reservations and past returns.",
        "Search / Status  : find books by title, author, category, ID or publisher.",
        "User management  : administrators list, create, update, delete users, grant roles.",
        "Book management  : administrators add, update, delete books and view details.",
        "Circulation      : administrators act on loans, view overdue loans and queues.",
        "Statistics       : totals, low-stock books, circulation ranking and PNG charts.",
        "Data / backup    : export/import users and books, back up and restore the database.",
    ])


def show_shortcut_help():
    _show_text("HELP - SHORTCUT KEYS", [
        "Number or letter in brackets : select a menu option (e.g. 1 or b).",
        "0 : go back to the previous menu (or log out / exit from the top level).",
        "h : show help at any menu.",
        "q : quit the program immediately.",
        "! : cancel the current input prompt.",
    ])


def show_business_rules():
    _show_text("HELP - BUSINESS RULES", [
        f"Loan period: {LOAN_PERIOD_DAYS} days. Overdue loans are flagged automatically.",
        f"Borrowing limit: {BORROW_LIMIT_USER} books for users, {BORROW_LIMIT_ADMIN} for administrators.",
        "A book can be borrowed once per user at a time (no duplicate loans).",
        "Reservations are allowed only when no copies are available and are served first-come.",
        f"Books with fewer than {LOW_STOCK_THRESHOLD} copies are listed as low stock.",
        "Books with active loans or reservations cannot be deleted.",
    ])


def help_menu():
    items = [
        ("i", "Input format instructions", show_input_help),
        ("f", "Function descriptions", show_function_help),
        ("k", "Shortcut keys", show_shortcut_help),
        ("b", "Business rules", show_business_rules),
    ]
    _menu("HELP", items, back_label="Back")


# ----- circulation (regular functions) ---------------------------------------
def borrow_flow():
    sid = _target_student()
    if sid is None:
        return
    bid = ask_valid("Book ID", validator.validate_book_id)
    if bid is None:
        return
    _report(*borrow_service.borrow_book(sid, bid))


def return_flow():
    sid = _target_student()
    if sid is None:
        return
    bid = ask_valid("Book ID", validator.validate_book_id)
    if bid is None:
        return
    _report(*borrow_service.return_book(sid, bid))


def reserve_flow():
    sid = _target_student()
    if sid is None:
        return
    bid = ask_valid("Book ID", validator.validate_book_id)
    if bid is None:
        return
    _report(*borrow_service.reserve_book(sid, bid))


def cancel_reservation_flow():
    sid = _target_student()
    if sid is None:
        return
    bid = ask_valid("Book ID", validator.validate_book_id)
    if bid is None:
        return
    _report(*borrow_service.cancel_reservation(sid, bid))


@login_required
def my_records():
    sid = _target_student() if auth_service.is_admin() else _current_id()
    if sid is None:
        return
    data = borrow_service.get_user_records(sid)
    print_header(f"CIRCULATION RECORDS - {sid}")
    print("\n  Currently borrowed:")
    print_table(_prepare_loans(data["borrowed"]),
                ["BookId", "BookName", "BorrowTime", "DueDate", "Overdue"])
    print("\n  Reservations:")
    reservation_rows = [{
        "QueueNo": r["BookingState"],
        "BookId": r["BookId"],
        "BookName": r["BookName"],
        "Status": "READY - available now" if r.get("Ready") else "waiting",
    } for r in data["reservations"]]
    print_table(reservation_rows, ["QueueNo", "BookId", "BookName", "Status"])
    print("\n  Past returns:")
    print_table(data["history"], ["BookId", "BookName", "BorrowTime", "ReturnTime"])
    ask("\n  Press Enter to continue...")


@login_required
def search_books_flow():
    print_header("BOOK SEARCH")
    print("  Leave a field empty to skip it. Filled fields are combined (AND).")
    fields = {}
    prompts = [
        ("title", "  Title keyword (partial match)"),
        ("author", "  Author (exact)"),
        ("category", "  Category (exact)"),
        ("book_id", "  Book ID (exact)"),
        ("publisher", "  Publisher (exact)"),
    ]
    for key, prompt in prompts:
        value = ask(f"{prompt}: ")
        ok, message = validator.validate_search_term(value)
        if not ok:
            print(f"  ! {message}")
            return
        fields[key] = value
    rows = book_service.search_books(**fields)
    print_table(rows, BOOK_COLUMNS)


@login_required
def book_status_flow():
    bid = ask_valid("Book ID", validator.validate_book_id)
    if bid is None:
        return
    status = book_service.get_book_status(bid)
    if status is None:
        print("  ! Book not found.")
        return
    print_header(f"BOOK STATUS - {bid}")
    print_details(status["book"])
    print(f"\n  Times borrowed: {status['times_borrowed']}")
    print("\n  Active loans:")
    print_table(status["active_loans"], ["StudentId", "Name", "BorrowTime"])
    print("\n  Reservation queue:")
    print_table(status["reservations"], ["QueueNo", "StudentId", "Name"])
    ask("\n  Press Enter to continue...")


@login_required
def user_menu(back_label="Logout"):
    user = _current_user()
    items = [
        ("b", "Borrow a book", borrow_flow),
        ("r", "Return a book", return_flow),
        ("v", "Reserve a book (queue)", reserve_flow),
        ("x", "Cancel a reservation", cancel_reservation_flow),
        ("m", "My circulation records", my_records),
        ("s", "Search books", search_books_flow),
        ("t", "Book status", book_status_flow),
    ]
    _menu(f"USER MENU - {user.get('Name')} ({user.get('StudentId')})", items, back_label=back_label)


# ----- administrator: book management ----------------------------------------
@admin_only
def add_book_flow():
    print_header("ADD BOOK")
    values = _collect([
        ("bid", "Book ID (ISBN recommended)", validator.validate_book_id, False, False),
    ])
    if values is None:
        return
    if book_service.get_book_by_id(values["bid"]):
        print("  ! This book ID already exists. Use 'Update book' to change it.")
        return
    details = _collect([
        ("title", "Book title", validator.validate_book_title, False, False),
        ("author", "Author", validator.validate_author, False, False),
        ("category", "Category (optional)", validator.validate_category, True, False),
        ("publisher", "Publisher (optional)", validator.validate_publisher, True, False),
        ("publish", "Publication date YYYY-MM-DD (optional)", validator.validate_optional_date, True, False),
        ("stock", "Stock quantity", validator.validate_stock, False, False),
    ])
    if details is None:
        return
    _report(*book_service.add_book(
        details["title"], values["bid"], details["author"],
        details["category"] or None, details["publisher"] or None,
        details["publish"] or None, int(details["stock"]),
    ))


@admin_only
def update_book_flow():
    bid = ask_valid("Book ID to update", validator.validate_book_id)
    if bid is None:
        return
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  ! Book not found.")
        return
    print_details(book)
    print("  Press Enter to keep the current value.")
    values = _collect([
        ("book_name", f"New title [{book['BookName']}]", validator.validate_book_title, True, False),
        ("auth", f"New author [{book['Auth']}]", validator.validate_author, True, False),
        ("category", f"New category [{book['Category'] or ''}]", validator.validate_category, True, False),
        ("publisher", f"New publisher [{book['Publisher'] or ''}]", validator.validate_publisher, True, False),
        ("publish_time", f"New publication date [{book['PublishTime'] or ''}]",
         validator.validate_optional_date, True, False),
        ("num_storage", f"New stock quantity [{book['NumStorage']}]", validator.validate_stock, True, False),
    ])
    if values is None:
        return
    changes = {key: value for key, value in values.items() if value != ""}
    if not changes:
        print("  No changes were made.")
        return
    _report(*book_service.update_book(bid, **changes))


@admin_only
def delete_book_flow():
    bid = ask_valid("Book ID to delete", validator.validate_book_id)
    if bid is None:
        return
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  ! Book not found.")
        return
    print_details(book)
    if not confirm(f"Delete book '{book['BookName']}' (ID {bid})? This cannot be undone."):
        print("  Deletion cancelled.")
        return
    _report(*book_service.delete_book(bid))


@admin_only
def list_books_flow():
    print_table(book_service.get_all_books(), BOOK_COLUMNS)


@admin_only
def book_management_menu():
    items = [
        ("a", "Add book", add_book_flow),
        ("u", "Update book", update_book_flow),
        ("d", "Delete book", delete_book_flow),
        ("s", "Search books", search_books_flow),
        ("t", "Book status", book_status_flow),
        ("l", "List all books", list_books_flow),
    ]
    _menu("BOOK MANAGEMENT", items, back_label="Back")


# ----- administrator: user management ----------------------------------------
@admin_only
def list_users_flow():
    print_table(user_service.get_all_users(), USER_COLUMNS)


@admin_only
def view_user_flow():
    sid = ask_valid("Student ID", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  ! User not found.")
        return
    print_details(user)


@admin_only
def update_user_flow():
    sid = ask_valid("Student ID to update", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  ! User not found.")
        return
    print_details(user)
    print("  Press Enter to keep the current value.")
    values = _collect([
        ("name", f"New name [{user['Name']}]", validator.validate_name, True, False),
        ("tel", f"New contact [{user.get('tel') or ''}]", validator.validate_contact, True, False),
        ("password", "New password", validator.validate_password, True, True),
    ])
    if values is None:
        return
    changes = {key: value for key, value in values.items() if value != ""}
    if not changes:
        print("  No changes were made.")
        return
    _report(*user_service.update_user(sid, **changes))


@admin_only
def delete_user_flow():
    sid = ask_valid("Student ID to delete", validator.validate_student_id)
    if sid is None:
        return
    if sid == _current_id():
        print("  ! You cannot delete your own account.")
        return
    if user_service.get_user_by_id(sid) is None:
        print("  ! User not found.")
        return
    if not confirm(f"Delete user {sid}? Their borrowing history will also be removed."):
        print("  Deletion cancelled.")
        return
    _report(*user_service.delete_user(sid, _current_id()))


@admin_only
def set_privilege_flow():
    sid = ask_valid("Student ID", validator.validate_student_id)
    if sid is None:
        return
    choice = ask_int("Role: 1 = administrator, 2 = regular user", 1, 2)
    if choice is None:
        return
    _report(*user_service.set_admin_privilege(sid, choice == 1, _current_id()))


@admin_only
def user_management_menu():
    items = [
        ("l", "List users", list_users_flow),
        ("v", "View user", view_user_flow),
        ("c", "Create user account", register_flow),
        ("u", "Update user", update_user_flow),
        ("d", "Delete user", delete_user_flow),
        ("p", "Change user privilege", set_privilege_flow),
    ]
    _menu("USER MANAGEMENT", items, back_label="Back")


# ----- administrator: circulation management ---------------------------------
@admin_only
def active_loans_flow():
    print_table(_prepare_loans(borrow_service.get_active_loans()), LOAN_COLUMNS)


@admin_only
def overdue_loans_flow():
    print_table(_prepare_loans(borrow_service.get_overdue_loans()), LOAN_COLUMNS)


@admin_only
def reservation_queues_flow():
    print_table(borrow_service.get_reservation_queues(),
                ["BookId", "BookName", "QueueNo", "StudentId", "Name"])


@admin_only
def circulation_menu():
    items = [
        ("b", "Borrow on behalf of a user", borrow_flow),
        ("r", "Return on behalf of a user", return_flow),
        ("l", "Active loans", active_loans_flow),
        ("o", "Overdue loans", overdue_loans_flow),
        ("e", "Reservation queues", reservation_queues_flow),
    ]
    _menu("CIRCULATION MANAGEMENT", items, back_label="Back")


# ----- administrator: statistics ---------------------------------------------
@admin_only
def summary_flow():
    summary = stats_service.get_summary()
    print_header("SYSTEM STATISTICS")
    labels = [
        ("total_books", "Total books"),
        ("total_copies", "Total copies (stock)"),
        ("available_copies", "Available copies"),
        ("total_users", "Total users"),
        ("active_loans", "Current loans"),
        ("overdue_loans", "Overdue loans"),
        ("reservations", "Current reservations"),
    ]
    for key, label in labels:
        print(f"  {label:<24}: {summary[key]}")
    ask("\n  Press Enter to continue...")


@admin_only
def low_stock_flow():
    print(f"  Books with stock below {LOW_STOCK_THRESHOLD}:")
    print_table(stats_service.get_low_stock(LOW_STOCK_THRESHOLD), ["BookName", "BookId", "NumStorage"])


@admin_only
def frequency_flow():
    rows = stats_service.get_circulation_frequency()
    ranked = [dict(row, Rank=index) for index, row in enumerate(rows, start=1)]
    print_table(ranked, ["Rank", "BookId", "BookName", "Times"])


@admin_only
def charts_flow():
    paths = chart_generator.generate_all()
    if not paths:
        print("  No charts were generated (no data yet, or matplotlib is not installed).")
        return
    for path in paths:
        print(f"  [OK] Chart saved: {path}")


@admin_only
def stats_menu():
    items = [
        ("s", "Summary", summary_flow),
        ("l", "Low-stock books", low_stock_flow),
        ("f", "Circulation frequency", frequency_flow),
        ("c", "Generate charts (PNG)", charts_flow),
    ]
    _menu("SYSTEM STATISTICS", items, back_label="Back")


# ----- administrator: data management and backup -----------------------------
@admin_only
def export_users_flow():
    path = data_io_service.export_users_csv()
    _report(path is not None,
            f"Users exported to {path}" if path else "Export failed. Check file permissions and the log.")


@admin_only
def export_books_json_flow():
    path = data_io_service.export_books_json()
    _report(path is not None,
            f"Books exported to {path}" if path else "Export failed. Check file permissions and the log.")


@admin_only
def export_books_csv_flow():
    path = data_io_service.export_books_csv()
    _report(path is not None,
            f"Books exported to {path}" if path else "Export failed. Check file permissions and the log.")


@admin_only
def import_users_flow():
    path = ask_valid("Path to a .json or .csv user file", _validate_path)
    if path is None:
        return
    _report(*data_io_service.import_users(path))


@admin_only
def import_books_flow():
    path = ask_valid("Path to a .json or .csv book file", _validate_path)
    if path is None:
        return
    _report(*data_io_service.import_books(path))


@admin_only
def backup_now_flow():
    path = backup_service.create_backup()
    _report(path is not None, f"Backup created: {path}" if path else "Backup failed; see the log.")


@admin_only
def list_backups_flow():
    backups = backup_service.list_backups()
    if not backups:
        print("  No backups found.")
        return
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {os.path.basename(path)}")


@admin_only
def restore_backup_flow():
    backups = backup_service.list_backups()
    if not backups:
        print("  No backups found.")
        return
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {os.path.basename(path)}")
    index = ask_int("Select backup number", 1, len(backups))
    if index is None:
        return
    if not confirm("Restore this backup? Current data will be replaced (a safety copy is made first)."):
        print("  Restore cancelled.")
        return
    _report(*backup_service.restore_backup(backups[index - 1]))


@admin_only
def clean_charts_flow():
    removed = chart_generator.cleanup_old_charts()
    if removed is False:
        _report(False, "Chart cleanup failed; see the log.")
    else:
        _report(True, f"Removed {removed} old chart file(s).")


@admin_only
def data_management_menu():
    items = [
        ("u", "Export users (CSV)", export_users_flow),
        ("j", "Export books (JSON)", export_books_json_flow),
        ("k", "Export books (CSV)", export_books_csv_flow),
        ("i", "Import users (JSON/CSV)", import_users_flow),
        ("m", "Import books (JSON/CSV)", import_books_flow),
        ("a", "Create backup now", backup_now_flow),
        ("l", "List backups", list_backups_flow),
        ("r", "Restore from backup", restore_backup_flow),
        ("c", "Clean up old chart files", clean_charts_flow),
    ]
    _menu("DATA MANAGEMENT AND BACKUP", items, back_label="Back")


# ----- top-level role menus --------------------------------------------------
@admin_only
def admin_menu():
    user = _current_user()
    items = [
        ("u", "User management", user_management_menu),
        ("b", "Book management", book_management_menu),
        ("c", "Circulation management", circulation_menu),
        ("s", "System statistics", stats_menu),
        ("d", "Data management and backup", data_management_menu),
        ("f", "Regular user functions", lambda: user_menu(back_label="Back")),
    ]
    _menu(f"ADMINISTRATOR MENU - {user.get('Name')} ({user.get('StudentId')})", items,
          back_label="Logout")
