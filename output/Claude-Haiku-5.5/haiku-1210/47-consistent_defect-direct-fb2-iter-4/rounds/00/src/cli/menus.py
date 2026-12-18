"""Multi-level command-line menus for the library system."""

import os
from collections import namedtuple

from cli.console import (
    CancelInput,
    ask,
    ask_optional,
    ask_password,
    ask_valid,
    confirm,
    print_header,
    print_table,
    read_line,
    read_secret,
)
from config.database_mode import db_mode_manager
from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.user_service import user_service
from utils.backup import backup_manager
from utils.chart_generator import chart_generator
from utils.database import TABLE_NAMES, DatabaseError, db_manager
from utils.logger import log_error
from utils.validators import validator

MenuItem = namedtuple("MenuItem", ["label", "key", "handler"])

BOOK_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"),
    ("Category", "Category"), ("Publisher", "Publisher"), ("PublishTime", "Published"),
    ("NumStorage", "Stock"), ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved"),
]
USER_COLUMNS = [("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"), ("tel", "Contact")]
LOAN_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("StudentId", "Student ID"),
    ("Name", "Borrower"), ("BorrowTime", "Borrowed"), ("DueDate", "Due date"), ("Status", "Status"),
]
QUEUE_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("QueuePosition", "Position"),
    ("StudentId", "Student ID"), ("Name", "Name"), ("BorrowTime", "Reserved on"),
]


# ----- generic menu machinery ---------------------------------------------
def _report(ok, message):
    print(f"[OK] {message}" if ok else f"[X] {message}")


def _sub(fn):
    """Wrap a submenu so that its 'back' result does not close the parent menu."""
    def wrapper():
        result = fn()
        return "exit" if result == "exit" else None
    return wrapper


def _show_shortcut_help():
    print("  Type the item number or its shortcut letter to select it.")
    print("  0 = back (or logout / exit at the main menu), ? = this help,")
    print("  /cancel = leave the current form and return to the menu.")


def run_menu(title, items, zero_result="back", zero_label="Back"):
    """Show a menu until a handler requests 'back' or 'exit' (returned to caller)."""
    while True:
        print()
        print_header(title)
        for number, item in enumerate(items, 1):
            print(f"  [{number}] {item.label:<34} shortcut: {item.key}")
        print(f"  [0] {zero_label}")
        print("  Type ? for shortcut help. Type /cancel inside forms to go back.")
        try:
            choice = input("Your choice: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            return "exit"
        if choice == "?":
            _show_shortcut_help()
            continue
        if choice == "0":
            return zero_result
        selected = next(
            (item for number, item in enumerate(items, 1) if choice in (str(number), item.key)),
            None,
        )
        if selected is None:
            print("  ! Invalid choice. Please try again.")
            continue
        try:
            result = selected.handler()
        except CancelInput:
            print("  Cancelled. Returning to the previous menu.")
            continue
        except Exception as exc:  # keep the program running on unexpected errors
            log_error("menu", f"{selected.label}: {exc}")
            print("  ! An unexpected error occurred. The operation was aborted.")
            continue
        if result in ("back", "exit"):
            return result


def _self_id():
    user = auth_service.current_user
    return user["StudentId"] if user else None


def _ask_student_id(default_sid=None):
    while True:
        if default_sid:
            text = read_line(f"Student ID [Enter = {default_sid}]: ")
            if not text:
                return default_sid
        else:
            text = read_line("Student ID: ")
        ok, error = validator.validate_student_id(text)
        if ok:
            return text
        print(f"  ! {error} (Type /cancel to go back)")


def _user_rows(users):
    return [
        {**user, "Role": "Administrator" if int(user.get("IsAdmin") or 0) == 1 else "Regular"}
        for user in users
    ]


def _short(text, length=20):
    text = str(text or "")
    return text if len(text) <= length else text[: length - 3] + "..."


# ----- main menu -----------------------------------------------------------
def run_main_menu():
    items = [
        MenuItem("Login", "l", _sub(login_flow)),
        MenuItem("Register new account", "r", register_flow),
        MenuItem("System information", "i", system_info_flow),
        MenuItem("Help", "h", _sub(help_menu)),
        MenuItem("Exit system", "x", lambda: "exit"),
    ]
    return run_menu("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", items,
                    zero_result="exit", zero_label="Exit system")


def login_flow():
    print("\nLogin (type /cancel to go back)")
    sid = ask_valid("Student ID", validator.validate_student_id)
    password = read_secret("Password: ")
    ok, message = auth_service.login(sid, password)
    _report(ok, message)
    if not ok:
        return None
    try:
        if auth_service.is_admin():
            return admin_menu()
        return user_menu()
    finally:
        auth_service.logout()


def register_flow():
    print("\nRegister a new account (type /cancel to go back)")
    sid = ask_valid("Student ID (letters/digits, max 30)", validator.validate_student_id)
    name = ask_valid("Name (Chinese or English, max 20)", validator.validate_name)
    password = ask_password("Password", confirm_twice=True)
    tel = ask_valid("Contact phone/e-mail (Enter to skip)", validator.validate_tel, allow_empty=True)
    ok, message = user_service.register_user(sid, name, password, tel or None)
    _report(ok, message)


def system_info_flow():
    print_header("System Information")
    print(f"  Database mode    : {db_mode_manager.mode or 'not selected'}")
    print(f"  Database file    : {db_manager.db_path}")
    print(f"  Connection status: {'OK' if db_manager.test_connection() else 'FAILED'}")
    for table in TABLE_NAMES:
        print(f"\n  Table '{table}':")
        try:
            columns = db_manager.describe_table(table)
        except DatabaseError:
            columns = []
        print_table(columns, [("name", "Column"), ("type", "Type"),
                              ("notnull", "Not null"), ("pk", "Primary key")])
    print(f"\n  Backup directory : {FILE_PATHS['backup_dir']}")
    print(f"  Automatic backup : every {BACKUP_INTERVAL_SECONDS // 3600} hour(s)")
    print(f"  Operation log    : {FILE_PATHS['operation_log']}")
    print(f"  System log       : {FILE_PATHS['system_log']}")


def help_menu():
    items = [
        MenuItem("Input format instructions", "i", help_input_formats),
        MenuItem("Function descriptions", "f", help_functions),
        MenuItem("Shortcut keys and navigation", "s", help_shortcuts),
        MenuItem("Business rules", "r", help_business_rules),
    ]
    return run_menu("HELP CENTER", items)


def help_input_formats():
    print_header("Input format instructions")
    print("  Student ID : 1-30 letters or digits, no special characters.")
    print("  Name       : 1-20 Chinese or English characters.")
    print("  Password   : 6-40 characters (stored as an MD5 hash).")
    print("  Contact    : optional phone number or e-mail address (max 30).")
    print("  Book ID    : 1-30 letters, digits, '-', '_', '.' or '/' (e.g. ISBN).")
    print("  Title      : 1-30 characters.   Author: 1-20 characters.")
    print("  Category   : optional, max 10.  Publisher: optional, max 30.")
    print("  Dates      : YYYY-MM-DD (valid calendar dates only).")
    print("  Stock      : non-negative whole number.")
    print("  Import files: .json (list of objects) or .csv with header row.")


def help_functions():
    print_header("Function descriptions")
    print("  Regular users : borrow, return, reserve (queue), search, history, book status.")
    print("  Administrators: user management, book management, circulation management,")
    print("                  statistics and charts, data import/export, backup and recovery.")
    print("  Borrowing does not require login; the student ID you enter identifies the borrower.")


def help_shortcuts():
    print_header("Shortcut keys and navigation")
    print("  Numbers or letters select a menu item; 0 goes back or logs out.")
    print("  '?' shows shortcut help in any menu.  '/cancel' leaves a form.")
    print("  Confirmation prompts accept 'y' to proceed; anything else cancels.")


def help_business_rules():
    print_header("Business rules")
    print("  Regular users may hold up to 5 books; administrators up to 10.")
    print("  A user may hold at most 2 copies of the same book.")
    print("  A book with no free copies cannot be borrowed; reserve it to join the queue.")
    print("  Reservations are limited to the stock quantity and served first-come, first-served.")
    print("  Loan period: 30 days. Books with stock below 5 are flagged as low stock.")
    print("  Books that have circulation records cannot be deleted.")


# ----- regular user menu ---------------------------------------------------
def user_menu(nested=False):
    user = auth_service.current_user
    if user is None:
        return "back"
    items = [
        MenuItem("Borrow a book", "b", lambda: borrow_flow(_self_id())),
        MenuItem("Return a book", "t", lambda: return_flow(_self_id())),
        MenuItem("Reserve a book (queue)", "e", lambda: reserve_flow(_self_id())),
        MenuItem("Search books", "s", search_flow),
        MenuItem("My circulation history", "m", lambda: history_flow(_self_id())),
        MenuItem("Book status", "k", book_status_flow),
        MenuItem("Exit system", "x", lambda: "exit"),
    ]
    zero_label = "Back to administrator menu" if nested else "Logout"
    return run_menu(f"REGULAR USER MENU - {user['Name']} ({user['StudentId']})", items,
                    zero_result="back", zero_label=zero_label)


def borrow_flow(default_sid=None):
    sid = _ask_student_id(default_sid)
    bid = ask_valid("Book ID", validator.validate_book_id)
    ok, message = borrow_service.borrow_book(sid, bid)
    _report(ok, message)


def return_flow(default_sid=None):
    sid = _ask_student_id(default_sid)
    bid = ask_valid("Book ID", validator.validate_book_id)
    ok, message = borrow_service.return_book(sid, bid)
    _report(ok, message)


def reserve_flow(default_sid=None):
    sid = _ask_student_id(default_sid)
    bid = ask_valid("Book ID", validator.validate_book_id)
    ok, message = borrow_service.reserve_book(sid, bid)
    _report(ok, message)


def cancel_reservation_flow():
    sid = _ask_student_id(None)
    bid = ask_valid("Book ID", validator.validate_book_id)
    ok, message = borrow_service.cancel_reservation(sid, bid)
    _report(ok, message)


def search_flow():
    print("Enter one or more conditions. Leave a field empty to skip it.")
    title = ask("Title keyword (fuzzy match)", allow_empty=True)
    author = ask("Author (exact match)", allow_empty=True)
    category = ask("Category (exact match)", allow_empty=True)
    book_id = ask("Book ID (exact match)", allow_empty=True)
    publisher = ask("Publisher (exact match)", allow_empty=True)
    if not any([title, author, category, book_id, publisher]):
        _report(False, "Please enter at least one search condition.")
        return None
    results = book_service.search_books(title=title, author=author, category=category,
                                        book_id=book_id, publisher=publisher)
    print_header(f"Search results ({len(results)} found)")
    print_table(results, BOOK_COLUMNS)
    return None


def history_flow(default_sid=None):
    sid = _ask_student_id(default_sid)
    if user_service.get_user_by_id(sid) is None:
        _report(False, f"Student ID '{sid}' is not registered.")
        return None
    history = borrow_service.get_user_history(sid)
    if history is None:
        _report(False, "Could not load the circulation history (database error).")
        return None
    print_header(f"Circulation history for {sid}")
    print(f"Currently borrowed ({len(history['current'])}):")
    print_table(history["current"], [("BookId", "Book ID"), ("BookName", "Title"),
                                     ("BorrowTime", "Borrowed"), ("DueDate", "Due date"),
                                     ("Status", "Status")])
    print(f"\nReservations ({len(history['reservations'])}):")
    print_table(history["reservations"], [("BookId", "Book ID"), ("BookName", "Title"),
                                          ("QueuePosition", "Queue position"),
                                          ("ReservedOn", "Reserved on")])
    print(f"\nPast records ({len(history['past'])}):")
    print_table(history["past"], [("BookId", "Book ID"), ("BookName", "Title"),
                                  ("BorrowTime", "Borrowed"), ("ReturnTime", "Returned")])
    return None


def book_status_flow():
    bid = ask_valid("Book ID", validator.validate_book_id)
    status = borrow_service.get_book_status(bid)
    if status is None:
        _report(False, f"Book '{bid}' was not found.")
        return None
    book = status["book"]
    print_header(f"Book status: {book['BookName']}")
    print(f"  Book ID        : {book['BookId']}")
    print(f"  Author         : {book['Auth']}")
    print(f"  Category       : {book['Category'] or '-'}")
    print(f"  Publisher      : {book['Publisher'] or '-'}")
    print(f"  Publish date   : {book['PublishTime'] or '-'}")
    print(f"  Total stock    : {book['NumStorage']}")
    print(f"  Available      : {book['NumCanBorrow']}")
    print(f"  Reserved (queue): {book['NumBookinged']}")
    print("\n  Current loans:")
    print_table(status["loans"], LOAN_COLUMNS)
    print("\n  Reservation queue:")
    print_table(status["queue"], QUEUE_COLUMNS)
    return None


# ----- administrator menu --------------------------------------------------
def admin_menu():
    items = [
        MenuItem("User management", "u", _sub(user_management_menu)),
        MenuItem("Book management", "b", _sub(book_management_menu)),
        MenuItem("Circulation management", "c", _sub(circulation_menu)),
        MenuItem("System statistics and charts", "s", statistics_flow),
        MenuItem("Data import / export", "d", _sub(data_menu)),
        MenuItem("Backup and recovery", "k", _sub(backup_menu)),
        MenuItem("Regular user functions", "r", _sub(lambda: user_menu(nested=True))),
        MenuItem("Exit system", "x", lambda: "exit"),
    ]
    return run_menu("ADMINISTRATOR MENU", items, zero_result="back", zero_label="Logout")


def user_management_menu():
    items = [
        MenuItem("List all users", "l", list_users_flow),
        MenuItem("View user details", "v", view_user_flow),
        MenuItem("Add user (register)", "a", register_flow),
        MenuItem("Update user information", "u", update_user_flow),
        MenuItem("Change user role (permission)", "p", change_role_flow),
        MenuItem("Delete user", "d", delete_user_flow),
    ]
    return run_menu("USER MANAGEMENT", items)


def list_users_flow():
    users = user_service.get_all_users()
    print_header(f"All users ({len(users)})")
    print_table(_user_rows(users), USER_COLUMNS)


def _print_user(user):
    role = "Administrator" if int(user.get("IsAdmin") or 0) == 1 else "Regular user"
    print(f"  Student ID : {user['StudentId']}")
    print(f"  Name       : {user['Name']}")
    print(f"  Role       : {role}")
    print(f"  Contact    : {user.get('tel') or '-'}")
    print(f"  Created    : {user.get('CreateTime') or '-'}")


def view_user_flow():
    sid = ask_valid("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        _report(False, f"User '{sid}' was not found.")
        return None
    print_header("User details")
    _print_user(user)
    history = borrow_service.get_user_history(sid) or {"current": [], "reservations": []}
    print(f"\n  Currently borrowed: {len(history['current'])}   Reservations: {len(history['reservations'])}")
    print_table(history["current"], LOAN_COLUMNS[:2] + LOAN_COLUMNS[4:])
    return None


def update_user_flow():
    sid = ask_valid("Student ID to update", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        _report(False, f"User '{sid}' was not found.")
        return None
    _print_user(user)
    name = ask_optional("New name", validator.validate_name)
    tel = ask_optional("New contact", validator.validate_tel)
    password = None
    if confirm("Change the password?"):
        password = ask_password("New password", confirm_twice=True)
    ok, message = user_service.update_user(sid, name=name, tel=tel, password=password)
    _report(ok, message)
    return None


def change_role_flow():
    sid = ask_valid("Student ID", validator.validate_student_id)
    current = auth_service.current_user
    if current and current["StudentId"] == sid:
        _report(False, "You cannot change your own role.")
        return None
    user = user_service.get_user_by_id(sid)
    if user is None:
        _report(False, f"User '{sid}' was not found.")
        return None
    is_admin = int(user.get("IsAdmin") or 0) == 1
    current_role = "Administrator" if is_admin else "Regular user"
    new_role = "Regular user" if is_admin else "Administrator"
    if not confirm(f"Change '{sid}' ({user['Name']}) from {current_role} to {new_role}?"):
        print("  Role change cancelled.")
        return None
    ok, message = user_service.set_role(sid, not is_admin)
    _report(ok, message)
    return None


def delete_user_flow():
    sid = ask_valid("Student ID to delete", validator.validate_student_id)
    current = auth_service.current_user
    if current and current["StudentId"] == sid:
        _report(False, "You cannot delete the account you are logged in with.")
        return None
    user = user_service.get_user_by_id(sid)
    if user is None:
        _report(False, f"User '{sid}' was not found.")
        return None
    _print_user(user)
    if not confirm(f"Permanently delete user '{sid}' ({user['Name']})? This cannot be undone."):
        print("  Deletion cancelled.")
        return None
    ok, message = user_service.delete_user(sid)
    _report(ok, message)
    return None


def book_management_menu():
    items = [
        MenuItem("List all books", "l", list_books_flow),
        MenuItem("Search books", "s", search_flow),
        MenuItem("Add book", "a", add_book_flow),
        MenuItem("Update book", "u", update_book_flow),
        MenuItem("Delete book", "d", delete_book_flow),
        MenuItem("Book status and circulation", "t", book_status_flow),
    ]
    return run_menu("BOOK MANAGEMENT", items)


def list_books_flow():
    books = book_service.get_all_books()
    print_header(f"All books ({len(books)})")
    print_table(books, BOOK_COLUMNS)
    return None


def add_book_flow():
    print("\nAdd a book (type /cancel to go back)")
    name = ask_valid("Title (1-30 characters)", validator.validate_book_name)
    bid = ask_valid("Book ID (1-30 characters, e.g. ISBN)", validator.validate_book_id)
    author = ask_valid("Author (1-20 characters)", validator.validate_author)
    category = ask_valid("Category (Enter to skip)", validator.validate_category, allow_empty=True)
    publisher = ask_valid("Publisher (Enter to skip)", validator.validate_publisher, allow_empty=True)
    publish = ask_valid("Publication date YYYY-MM-DD (Enter to skip)",
                        validator.validate_optional_date, allow_empty=True)
    stock = ask_valid("Stock quantity (non-negative integer)", validator.validate_stock)
    ok, message = book_service.add_book(name, bid, author, category or None,
                                        publisher or None, publish or None, stock)
    _report(ok, message)
    return None


def update_book_flow():
    bid = ask_valid("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        _report(False, f"Book '{bid}' was not found.")
        return None
    print(f"  Current: {book['BookName']} | {book['Auth']} | stock {book['NumStorage']} "
          f"| available {book['NumCanBorrow']}")
    print("  Leave a field empty to keep its current value.")
    name = ask_optional("New title", validator.validate_book_name)
    author = ask_optional("New author", validator.validate_author)
    category = ask_optional("New category", validator.validate_category)
    publisher = ask_optional("New publisher", validator.validate_publisher)
    publish = ask_optional("New publication date", validator.validate_optional_date)
    stock = ask_optional("New stock quantity", validator.validate_stock)
    if all(value is None for value in (name, author, category, publisher, publish, stock)):
        _report(False, "No changes were entered.")
        return None
    ok, message = book_service.update_book(bid, book_name=name, auth=author, category=category,
                                           publisher=publisher, publish_time=publish,
                                           num_storage=stock)
    _report(ok, message)
    return None


def delete_book_flow():
    bid = ask_valid("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        _report(False, f"Book '{bid}' was not found.")
        return None
    print(f"  Title: {book['BookName']} | Author: {book['Auth']} | Stock: {book['NumStorage']}")
    if not confirm(f"Permanently delete book '{bid}'?"):
        print("  Deletion cancelled.")
        return None
    ok, message = book_service.delete_book(bid)
    _report(ok, message)
    return None


def circulation_menu():
    items = [
        MenuItem("Active loans (all users)", "l", active_loans_flow),
        MenuItem("Reservation queues", "q", reservations_flow),
        MenuItem("Return a book for a user", "r", lambda: return_flow(None)),
        MenuItem("Cancel a reservation", "c", cancel_reservation_flow),
        MenuItem("View a user's circulation history", "h", lambda: history_flow(None)),
    ]
    return run_menu("CIRCULATION MANAGEMENT", items)


def active_loans_flow():
    loans = borrow_service.get_active_loans()
    print_header(f"Active loans ({len(loans)})")
    print_table(loans, LOAN_COLUMNS)
    return None


def reservations_flow():
    queue = borrow_service.get_reservations()
    print_header(f"Reservation queues ({len(queue)} reservation(s))")
    print_table(queue, QUEUE_COLUMNS)
    return None


def statistics_flow():
    books = book_service.get_all_books()
    users = user_service.get_all_users()
    loans = borrow_service.count_active_loans()
    reservations = borrow_service.count_reservations()
    total_copies = sum(int(book["NumStorage"] or 0) for book in books)
    available = sum(int(book["NumCanBorrow"] or 0) for book in books)
    loaned = total_copies - available

    print_header("System Statistics")
    print(f"  Total books (titles/records): {len(books)}")
    print(f"  Total copies in stock       : {total_copies}")
    print(f"  Copies currently available  : {available}")
    print(f"  Total registered users      : {len(users)}")
    print(f"  Current loans               : {loans}")
    print(f"  Current reservations        : {reservations}")

    print(f"\n  Books with stock below {LOW_STOCK_THRESHOLD} (insufficient stock):")
    print_table(book_service.get_low_stock_books(),
                [("BookId", "Book ID"), ("BookName", "Title"), ("NumStorage", "Stock")])

    print("\n  Circulation frequency (most circulated first):")
    frequency = borrow_service.get_circulation_frequency()
    print_table(frequency, [("BookId", "Book ID"), ("BookName", "Title"), ("Times", "Times circulated")])

    if confirm("Generate statistical charts (saved as PNG in data/charts)?"):
        chart_generator.clean_old_charts(days=30)
        generated = []
        top = [row for row in frequency if int(row["Times"] or 0) > 0][:10]
        if top:
            path = chart_generator.bar_chart(
                [_short(row["BookName"]) for row in top],
                [int(row["Times"]) for row in top],
                "Top circulated books", name="circulation_frequency", ylabel="Times borrowed")
            generated.append(path)
        path = chart_generator.pie_chart(["Available", "On loan"], [available, loaned],
                                         "Copy status", name="copy_status")
        generated.append(path)
        categories = book_service.get_category_counts()
        path = chart_generator.pie_chart([row["Category"] for row in categories],
                                         [int(row["Total"]) for row in categories],
                                         "Books by category", name="category_distribution")
        generated.append(path)
        saved = [path for path in generated if path]
        if saved:
            for path in saved:
                _report(True, f"Chart saved: {path}")
        else:
            _report(False, "No chart was generated (no data, or matplotlib is not installed).")
    return None


def data_menu():
    items = [
        MenuItem("Export users to CSV", "u", export_users_flow),
        MenuItem("Export books to JSON", "b", export_books_flow),
        MenuItem("Import users (JSON or CSV)", "i", import_users_flow),
        MenuItem("Import books (JSON or CSV)", "m", import_books_flow),
    ]
    return run_menu("DATA IMPORT / EXPORT", items)


def export_users_flow():
    ok, message = data_io_service.export_users_csv()
    _report(ok, message)
    return None


def export_books_flow():
    ok, message = data_io_service.export_books_json()
    _report(ok, message)
    return None


def _ask_file_path():
    return ask("Path to a .json or .csv file").strip('"').strip("'")


def import_users_flow():
    ok, message = data_io_service.import_users(_ask_file_path())
    _report(ok, message)
    return None


def import_books_flow():
    ok, message = data_io_service.import_books(_ask_file_path())
    _report(ok, message)
    return None


def backup_menu():
    items = [
        MenuItem("Create backup now", "c", backup_now_flow),
        MenuItem("List backups", "l", list_backups_flow),
        MenuItem("Restore from backup", "r", restore_flow),
    ]
    return run_menu("BACKUP AND RECOVERY", items)


def backup_now_flow():
    path = backup_manager.create_backup()
    if path:
        _report(True, f"Backup created: {path}")
    else:
        _report(False, "Backup failed. See logs/system.log for details.")
    return None


def list_backups_flow():
    backups = backup_manager.list_backups()
    print(f"  Backup directory: {FILE_PATHS['backup_dir']}")
    print(f"  Automatic backups run every {BACKUP_INTERVAL_SECONDS // 3600} hour(s).")
    if not backups:
        print("  (no backups found)")
    for number, path in enumerate(backups, 1):
        print(f"  [{number}] {os.path.basename(path)}")
    return None


def restore_flow():
    backups = backup_manager.list_backups()
    list_backups_flow()
    choice = ask("Enter a backup number or a full file path")
    if choice.isdigit() and 1 <= int(choice) <= len(backups):
        path = backups[int(choice) - 1]
    else:
        path = choice.strip('"').strip("'")
    if not confirm("Restoring overwrites the current database. Continue?"):
        print("  Restore cancelled.")
        return None
    if backup_manager.restore_backup(path):
        _report(True, f"Database restored from {path}")
    else:
        _report(False, "Restore failed. Check the file and logs/system.log.")
    return None
