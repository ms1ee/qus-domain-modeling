"""Multi-level command-line menus with shortcut keys, input validation and confirmations."""
import getpass
import os

from config.database_mode import db_mode_manager
from config.settings import BORROW_LIMIT_ADMIN, BORROW_LIMIT_USER, FILE_PATHS, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.database import db_manager, describe_tables
from utils.logger import log_error, read_recent_logs
from utils.validators import validator


class CancelInput(Exception):
    """Raised when the user types /cancel at any prompt."""


# ---------------------------------------------------------------- input helpers

def _read(label):
    text = input(label).strip()
    if text == "/cancel":
        raise CancelInput()
    return text


def ask(label, validate=None, optional=False):
    """Prompt until valid input is given. Returns the stripped text, or None for skipped optional input."""
    while True:
        text = _read(f"{label}: ")
        if text == "" and optional:
            return None
        if validate is None:
            if text:
                return text
            print("  Input cannot be empty.")
            continue
        ok, msg = validate(text)
        if ok:
            return text
        print(f"  Invalid input: {msg}")


def ask_password(label):
    while True:
        text = getpass.getpass(f"{label} (6-32 characters, /cancel to abort): ")
        if text == "/cancel":
            raise CancelInput()
        ok, msg = validator.validate_password(text)
        if ok:
            return text
        print(f"  Invalid input: {msg}")


def ask_yes_no(question):
    return _read(f"{question} [y/N]: ").lower() in ("y", "yes")


def print_result(ok, message):
    print(f"  [{'SUCCESS' if ok else 'FAILED'}] {message}")


def _fit(value, width):
    text = "" if value is None else str(value)
    return text[:width].ljust(width)


def _require_admin():
    if not auth_service.is_admin():
        print("  Permission denied: administrator access is required.")
        return False
    return True


def _run_handler(handler):
    try:
        handler()
    except CancelInput:
        print("  Operation cancelled.")
    except EOFError:
        raise
    except Exception as exc:  # noqa: BLE001 - keep the program running on unexpected errors
        log_error("menu_action", repr(exc))
        print("  An unexpected error occurred. The operation was not completed.")


def run_menu(title, options, back_label="Back"):
    """Show a numbered menu with shortcut keys. options: list of (shortcut, label, handler)."""
    while True:
        print()
        print(f"=== {title} ===")
        for idx, (shortcut, label, _) in enumerate(options, 1):
            print(f"  {idx}. {label} [{shortcut}]")
        print(f"  0. {back_label} [0]")
        print("  h. Help [h]")
        choice = input("Select an option: ").strip().lower()
        if choice == "0":
            return
        if choice == "h":
            show_help()
            continue
        handler = None
        for idx, (shortcut, _, fn) in enumerate(options, 1):
            if choice in (str(idx), shortcut):
                handler = fn
                break
        if handler is None:
            print("  Invalid option. Enter a number, a shortcut key, or h for help.")
            continue
        _run_handler(handler)


def print_table_structure():
    """Print the structure of the user, book and user_book tables."""
    for name, columns in describe_tables().items():
        if columns is None:
            print(f"  Table '{name}': ERROR (cannot be read)")
            continue
        print(f"  Table '{name}' ({len(columns)} columns):")
        for col_name, col_type, is_pk in columns:
            suffix = " (PRIMARY KEY)" if is_pk else ""
            print(f"    - {col_name} {col_type}{suffix}")


def print_books(books):
    if not books:
        print("  No books found.")
        return
    header = (f"{'Book ID':<14} {'Title':<24} {'Author':<14} {'Category':<10} {'Publisher':<14} "
              f"{'Published':<10} {'Stock':>5} {'Avail':>5} {'Resv':>4}")
    print(header)
    print("-" * len(header))
    for b in books:
        print(f"{_fit(b.get('BookId'), 14)} {_fit(b.get('BookName'), 24)} {_fit(b.get('Auth'), 14)} "
              f"{_fit(b.get('Category') or '-', 10)} {_fit(b.get('Publisher') or '-', 14)} "
              f"{_fit(b.get('PublishTime') or '-', 10)} {str(b.get('NumStorage')):>5} "
              f"{str(b.get('NumCanBorrow')):>5} {str(b.get('NumBookinged')):>4}")


# ---------------------------------------------------------------- main menu

def main_menu():
    while True:
        print()
        print("=== LIBRARY MANAGEMENT SYSTEM ===")
        print("  1. Log in [l]")
        print("  2. Register new account [r]")
        print("  3. System information [i]")
        print("  4. Help [h]")
        print("  5. Exit system [x]")
        choice = input("Select an option: ").strip().lower()
        if choice in ("1", "l"):
            _run_handler(handle_login)
        elif choice in ("2", "r"):
            _run_handler(handle_register)
        elif choice in ("3", "i"):
            _run_handler(show_system_info)
        elif choice in ("4", "h"):
            show_help()
        elif choice in ("5", "x", "exit"):
            if ask_yes_no("Exit the system?"):
                print("Goodbye!")
                return
        else:
            print("  Invalid option. Enter a number, a shortcut key, or h for help.")


def handle_login():
    sid = ask("Student ID", validator.validate_student_id)
    password = getpass.getpass("Password: ")
    if password == "/cancel":
        raise CancelInput()
    ok, msg = auth_service.login(sid, password)
    print_result(ok, msg)
    if not ok:
        return
    if auth_service.is_admin():
        admin_menu()
    else:
        user_menu(back_label="Logout")
    auth_service.logout()
    print("  You have logged out.")


def handle_register():
    sid = ask("Student ID (1-20 letters/digits)", validator.validate_student_id)
    name = ask("Name", validator.validate_name)
    password = ask_password("Password")
    confirm = getpass.getpass("Confirm password: ")
    if confirm == "/cancel":
        raise CancelInput()
    if confirm != password:
        print_result(False, "Passwords do not match.")
        return
    tel = ask("Contact phone/email (optional)", validator.validate_tel, optional=True)
    ok, msg = user_service.register_user(sid, name, password, tel)
    print_result(ok, msg)


def show_system_info():
    print(f"  Database mode: {db_mode_manager.current_mode}")
    print(f"  Database file: {db_manager.db_path}")
    print(f"  Connection: {'OK' if db_manager.test_connection() else 'FAILED'}")
    print_table_structure()
    summary = stats_service.get_summary()
    print(f"  Books: {summary['total_books']}  Users: {summary['total_users']}  "
          f"Active loans: {summary['active_loans']}  Reservations: {summary['reservations']}")
    for key in ("data_dir", "log_dir", "log_file", "chart_dir", "backup_dir", "export_dir"):
        print(f"  {key}: {FILE_PATHS[key]}")
    print(f"  Borrow limits: regular users {BORROW_LIMIT_USER}, administrators {BORROW_LIMIT_ADMIN}; "
          f"loan period {LOAN_PERIOD_DAYS} days")


def show_help():
    print()
    print("=== HELP ===")
    print("Input formats:")
    print("  Student ID : 1-20 letters or digits, no special characters")
    print("  Password   : 6-32 characters")
    print("  Name       : 1-20 characters (Chinese or English)")
    print("  Book ID    : 1-30 letters, digits, '-' or '_' (ISBN recommended)")
    print("  Dates      : YYYY-MM-DD (e.g. 2024-03-15)")
    print("  Quantities : non-negative whole numbers")
    print("Functions:")
    print("  Regular users : borrow, return, reserve (queue), cancel reservation, search books,")
    print(f"                  view my records, book status. Borrow limit: {BORROW_LIMIT_USER} books.")
    print("  Administrators: user management, book management, circulation management,")
    print("                  system statistics & charts, data import/export, backup & restore,")
    print("                  system log. Borrow limit: " f"{BORROW_LIMIT_ADMIN} books.")
    print("Shortcut keys:")
    print("  Enter the number or the letter shown in [brackets] in each menu.")
    print("  0 = back / logout, h = help, /cancel = abort any input prompt.")
    print("  Main menu: l = log in, r = register, i = system info, h = help, x = exit.")
    print()


# ---------------------------------------------------------------- user functions

def user_menu(back_label="Back"):
    if not auth_service.is_logged_in():
        print("  Please log in first.")
        return
    options = [
        ("w", "Borrow a book", do_borrow),
        ("r", "Return a book", do_return),
        ("v", "Reserve a book (queue)", do_reserve),
        ("n", "Cancel a reservation", do_cancel_reservation),
        ("s", "Search books", search_books_menu),
        ("m", "My circulation records", show_my_records),
        ("t", "Book status query", show_book_status),
    ]
    user = auth_service.current_user
    run_menu(f"USER MENU - {user['Name']} ({user['StudentId']})", options, back_label)


def do_borrow():
    bid = ask("Book ID to borrow", validator.validate_book_id)
    ok, msg = borrow_service.borrow_book(auth_service.actor_id(), bid)
    print_result(ok, msg)


def do_return():
    bid = ask("Book ID to return", validator.validate_book_id)
    ok, msg = borrow_service.return_book(auth_service.actor_id(), bid)
    print_result(ok, msg)


def do_reserve():
    bid = ask("Book ID to reserve", validator.validate_book_id)
    ok, msg = borrow_service.reserve_book(auth_service.actor_id(), bid)
    print_result(ok, msg)


def do_cancel_reservation():
    bid = ask("Book ID of reservation to cancel", validator.validate_book_id)
    ok, msg = borrow_service.cancel_reservation(auth_service.actor_id(), bid)
    print_result(ok, msg)


def search_books_menu():
    print("  Enter one or more conditions. Leave a field blank to skip it.")
    title = ask("Title keyword (fuzzy)", optional=True)
    author = ask("Author (exact)", validator.validate_author, optional=True)
    category = ask("Category (exact)", validator.validate_category, optional=True)
    book_id = ask("Book ID (exact)", validator.validate_book_id, optional=True)
    publisher = ask("Publisher (exact)", validator.validate_publisher, optional=True)
    results = book_service.search_books(title, author, category, book_id, publisher)
    print(f"  {len(results)} book(s) found.")
    print_books(results)


def show_my_records():
    sid = auth_service.actor_id()
    records = borrow_service.get_user_records(sid)
    print(f"  --- Currently borrowed ({len(records['borrowed'])}) ---")
    for r in records["borrowed"]:
        status = "OVERDUE" if r["Overdue"] else "on loan"
        print(f"    {r['BookId']}  {r.get('BookName') or '-'}  borrowed {r['BorrowTime']}  "
              f"due {r['DueDate']}  [{status}]")
    print(f"  --- Reservations ({len(records['reservations'])}) ---")
    for r in records["reservations"]:
        print(f"    {r['BookId']}  {r.get('BookName') or '-'}  queue number {r['BookingState']}")
    print(f"  --- Past records ({len(records['history'])}) ---")
    for r in records["history"]:
        print(f"    {r['BookId']}  {r.get('BookName') or '-'}  borrowed {r['BorrowTime']}  "
              f"returned {r['ReturnTime']}")


def show_book_status():
    bid = ask("Book ID", validator.validate_book_id)
    status = book_service.get_book_status(bid)
    if status is None:
        print_result(False, "Book not found.")
        return
    book = status["book"]
    print(f"  Title: {book['BookName']}  Author: {book['Auth']}  Category: {book['Category'] or '-'}")
    print(f"  Publisher: {book['Publisher'] or '-'}  Published: {book['PublishTime'] or '-'}")
    print(f"  Stock: {book['NumStorage']}  Available: {book['NumCanBorrow']}  "
          f"Reservations: {book['NumBookinged']}  Circulation records: {status['total_records']}")
    print(f"  Current borrowers ({len(status['active_loans'])}):")
    for loan in status["active_loans"]:
        print(f"    {loan['StudentId']} since {loan['BorrowTime']}")
    print(f"  Reservation queue ({len(status['reservations'])}):")
    for res in status["reservations"]:
        print(f"    #{res['BookingState']} {res['StudentId']}")


# ---------------------------------------------------------------- admin menus

def admin_menu():
    if not _require_admin():
        return
    options = [
        ("u", "User management", user_management_menu),
        ("b", "Book management", book_management_menu),
        ("c", "Circulation management", circulation_menu),
        ("s", "System statistics & charts", statistics_menu),
        ("d", "Data import/export & backup", data_menu),
        ("p", "Regular user functions", lambda: user_menu(back_label="Back")),
        ("l", "View system log", view_system_log),
    ]
    user = auth_service.current_user
    run_menu(f"ADMIN MENU - {user['Name']} ({user['StudentId']})", options, back_label="Logout")


def user_management_menu():
    if not _require_admin():
        return
    options = [
        ("a", "Add user", handle_register),
        ("u", "Update user", update_user_ui),
        ("d", "Delete user", delete_user_ui),
        ("p", "Change user permission", change_permission_ui),
        ("l", "List users", list_users_ui),
    ]
    run_menu("USER MANAGEMENT", options)


def list_users_ui():
    users = user_service.get_all_users()
    print(f"  {'Student ID':<20} {'Name':<20} {'Role':<14} {'Contact':<24} {'Created':<19}")
    for u in users:
        role = "Administrator" if int(u["IsAdmin"] or 0) == 1 else "Regular user"
        print(f"  {_fit(u['StudentId'], 20)} {_fit(u['Name'], 20)} {_fit(role, 14)} "
              f"{_fit(u['tel'] or '-', 24)} {_fit(u['CreateTime'], 19)}")
    print(f"  Total: {len(users)}")


def update_user_ui():
    sid = ask("Student ID of user to update", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_result(False, "User not found.")
        return
    print(f"  Current name: {user['Name']}  contact: {user['tel'] or '-'}")
    name = ask("New name (blank to keep)", validator.validate_name, optional=True)
    tel = ask("New contact (blank to keep)", validator.validate_tel, optional=True)
    password = ask_password("New password") if ask_yes_no("Change the password?") else None
    if name is None and tel is None and password is None:
        print("  No changes were made.")
        return
    ok, msg = user_service.update_user(sid, name=name, tel=tel, password=password)
    print_result(ok, msg)


def delete_user_ui():
    sid = ask("Student ID of user to delete", validator.validate_student_id)
    if sid == auth_service.actor_id():
        print_result(False, "You cannot delete the account you are logged in with.")
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_result(False, "User not found.")
        return
    if not ask_yes_no(f"Confirm deletion of user {sid} ({user['Name']})? This cannot be undone"):
        print("  Deletion cancelled.")
        return
    ok, msg = user_service.delete_user(sid)
    print_result(ok, msg)


def change_permission_ui():
    sid = ask("Student ID of user", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_result(False, "User not found.")
        return
    current = "Administrator" if int(user["IsAdmin"] or 0) == 1 else "Regular user"
    print(f"  Current role: {current}")
    make_admin = ask_yes_no("Grant administrator privileges? (n = regular user)")
    new_role = "Administrator" if make_admin else "Regular user"
    if not ask_yes_no(f"Set the role of {sid} to {new_role}?"):
        print("  Change cancelled.")
        return
    ok, msg = user_service.set_user_role(sid, make_admin)
    print_result(ok, msg)


def book_management_menu():
    if not _require_admin():
        return
    options = [
        ("a", "Add book", add_book_ui),
        ("u", "Update book", update_book_ui),
        ("d", "Delete book", delete_book_ui),
        ("s", "Search books", search_books_menu),
        ("t", "Book status query", show_book_status),
        ("l", "List all books", lambda: print_books(book_service.get_all_books())),
    ]
    run_menu("BOOK MANAGEMENT", options)


def add_book_ui():
    title = ask("Book title", validator.validate_book_name)
    bid = ask("Book ID (ISBN recommended)", validator.validate_book_id)
    if book_service.get_book_by_id(bid) is not None:
        print_result(False, "A book with this ID already exists.")
        return
    author = ask("Author", validator.validate_author)
    category = ask("Category (optional)", validator.validate_category, optional=True)
    publisher = ask("Publisher (optional)", validator.validate_publisher, optional=True)
    publish_date = ask("Publication date YYYY-MM-DD (optional)", validator.validate_date, optional=True)
    stock = ask("Stock quantity", lambda v: validator.validate_non_negative_int(v, "Stock quantity"))
    ok, msg = book_service.add_book(title, bid, author, category, publisher, publish_date, int(stock))
    print_result(ok, msg)


def update_book_ui():
    bid = ask("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print_result(False, "Book not found.")
        return
    print(f"  Current: '{book['BookName']}' by {book['Auth']}, stock {book['NumStorage']}, "
          f"available {book['NumCanBorrow']}")
    print("  Leave a field blank to keep its current value.")
    kwargs = {}
    title = ask("New title", validator.validate_book_name, optional=True)
    author = ask("New author", validator.validate_author, optional=True)
    category = ask("New category", validator.validate_category, optional=True)
    publisher = ask("New publisher", validator.validate_publisher, optional=True)
    publish_date = ask("New publication date YYYY-MM-DD", validator.validate_date, optional=True)
    stock = ask("New stock quantity", lambda v: validator.validate_non_negative_int(v, "Stock quantity"),
                optional=True)
    if title is not None:
        kwargs["book_name"] = title
    if author is not None:
        kwargs["auth"] = author
    if category is not None:
        kwargs["category"] = category
    if publisher is not None:
        kwargs["publisher"] = publisher
    if publish_date is not None:
        kwargs["publish_time"] = publish_date
    if stock is not None:
        kwargs["num_storage"] = int(stock)
    if not kwargs:
        print("  No changes were made.")
        return
    ok, msg = book_service.update_book(bid, **kwargs)
    print_result(ok, msg)


def delete_book_ui():
    bid = ask("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print_result(False, "Book not found.")
        return
    if not ask_yes_no(f"Confirm deletion of '{book['BookName']}' ({bid})? This cannot be undone"):
        print("  Deletion cancelled.")
        return
    ok, msg = book_service.delete_book(bid)
    print_result(ok, msg)


def circulation_menu():
    if not _require_admin():
        return
    options = [
        ("l", "Active loans", show_active_loans),
        ("q", "Reservation queues", show_reservations),
        ("o", "Overdue books", show_overdue),
    ]
    run_menu("CIRCULATION MANAGEMENT", options)


def show_active_loans():
    loans = borrow_service.list_active_loans()
    print(f"  {'Student ID':<20} {'Book ID':<14} {'Title':<24} {'Borrowed':<11} {'Due':<11} Status")
    for loan in loans:
        status = "OVERDUE" if loan["Overdue"] else "on loan"
        print(f"  {_fit(loan['StudentId'], 20)} {_fit(loan['BookId'], 14)} "
              f"{_fit(loan.get('BookName'), 24)} {_fit(loan['BorrowTime'], 11)} "
              f"{_fit(loan['DueDate'], 11)} {status}")
    print(f"  Total active loans: {len(loans)}")


def show_reservations():
    entries = borrow_service.list_reservations()
    if not entries:
        print("  No reservations in the queue.")
        return
    for entry in entries:
        print(f"  {entry['BookId']} {entry.get('BookName') or '-'}: queue #{entry['BookingState']} "
              f"student {entry['StudentId']}")


def show_overdue():
    overdue = [loan for loan in borrow_service.list_active_loans() if loan["Overdue"]]
    if not overdue:
        print("  No overdue books.")
        return
    for loan in overdue:
        print(f"  {loan['BookId']} {loan.get('BookName') or '-'} borrowed by {loan['StudentId']}, "
              f"due {loan['DueDate']}")


def statistics_menu():
    if not _require_admin():
        return
    options = [
        ("s", "Summary", show_summary),
        ("l", "Low stock books", show_low_stock),
        ("f", "Circulation frequency", show_frequency),
        ("c", "Generate charts (PNG)", generate_charts),
        ("x", "Clean old chart files", clean_charts),
    ]
    run_menu("SYSTEM STATISTICS", options)


def show_summary():
    s = stats_service.get_summary()
    print(f"  Total books: {s['total_books']}")
    print(f"  Total users: {s['total_users']}")
    print(f"  Current loans: {s['active_loans']}")
    print(f"  Current reservations: {s['reservations']}")


def show_low_stock():
    books = stats_service.get_low_stock_books()
    if not books:
        print("  No books with insufficient stock.")
        return
    for b in books:
        print(f"  {b['BookName']} ({b['BookId']}): stock {b['NumStorage']}")


def show_frequency():
    rows = stats_service.get_circulation_frequency()
    for row in rows:
        print(f"  {row['Frequency']:>4}  {row['BookName']} ({row['BookId']})")
    if not rows:
        print("  No books found.")


def generate_charts():
    for label, fn in (
        ("Circulation bar chart", chart_generator.generate_circulation_bar_chart),
        ("Category pie chart", chart_generator.generate_category_pie_chart),
        ("Stock bar chart", chart_generator.generate_stock_bar_chart),
    ):
        path = fn()
        if path:
            print(f"  {label} saved to {path}")
        else:
            print(f"  {label}: no data or chart could not be generated.")


def clean_charts():
    removed = chart_generator.cleanup_old_charts()
    print(f"  Removed {removed} outdated chart file(s).")


def data_menu():
    if not _require_admin():
        return
    options = [
        ("e", "Export users (CSV)", export_users_ui),
        ("j", "Export books (JSON)", lambda: _print_export(data_io_service.export_books_json())),
        ("v", "Export books (CSV)", lambda: _print_export(data_io_service.export_books_csv())),
        ("i", "Import data (JSON/CSV)", import_data_ui),
        ("k", "Create backup now", create_backup_ui),
        ("r", "Restore from backup", restore_backup_ui),
        ("p", "Start periodic backup (daily)", start_periodic_ui),
        ("g", "List backups", list_backups_ui),
    ]
    run_menu("DATA IMPORT/EXPORT & BACKUP", options)


def _print_export(result):
    ok, message = result
    if ok:
        print_result(True, f"Exported to {message}")
    else:
        print_result(False, message)


def export_users_ui():
    _print_export(data_io_service.export_users_csv())


def import_data_ui():
    data_type = ask("Data type (books or users)",
                    lambda v: (v.lower() in ("books", "users"), "Enter 'books' or 'users'."))
    path = ask("Path to .json or .csv file")
    if not os.path.isfile(path):
        print_result(False, "File not found.")
        return
    if data_type.lower() == "books":
        ok, msg = data_io_service.import_books(path)
    else:
        ok, msg = data_io_service.import_users(path)
    print_result(ok, msg)


def create_backup_ui():
    ok, msg = backup_service.create_backup()
    print_result(ok, msg if ok else msg)


def restore_backup_ui():
    backups = backup_service.list_backups()
    if not backups:
        print_result(False, "No backup files found in data/backup.")
        return
    print("  Available backups (latest last):")
    for path in backups:
        print(f"    {path}")
    path = ask(f"Backup file path (blank = latest: {os.path.basename(backups[-1])})", optional=True)
    target = path or backups[-1]
    if not ask_yes_no("This will overwrite the current database. Continue?"):
        print("  Restore cancelled.")
        return
    ok, msg = backup_service.restore_backup(target)
    print_result(ok, msg)
    if ok:
        raise CancelInput()


def start_periodic_ui():
    backup_service.start_periodic_backup()
    print_result(True, "Automatic backups started (every 24 hours).")


def list_backups_ui():
    backups = backup_service.list_backups()
    if not backups:
        print("  No backup files found.")
    for path in backups:
        print(f"  {path}")


def view_system_log():
    if not _require_admin():
        return
    lines = read_recent_logs(30)
    if lines is None:
        print_result(False, "The log file cannot be read.")
        return
    if not lines:
        print("  The log is empty.")
    for line in lines:
        print(f"  {line}")
