"""Multi-level command-line menus for guests, regular users and administrators."""
import os

from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.validators import validator
from ui.console import (
    confirm,
    print_header,
    print_result,
    print_rows,
    read_input,
    read_password,
    read_password_validated,
    read_validated,
    run_menu,
)


# ----- help ----------------------------------------------------------------
def _help_inputs():
    print_header("HELP - INPUT FORMATS")
    print("  Student ID : 1-20 letters or digits, no spaces or symbols.")
    print("  Name       : 1-20 characters; letters (Chinese or English), spaces, '.', '-', apostrophe.")
    print("  Password   : 6-40 characters. Stored only as an MD5 hash.")
    print("  Contact    : optional phone number or email, up to 30 characters.")
    print("  Book ID    : 1-30 letters, digits or hyphens (ISBN recommended), must be unique.")
    print("  Title      : 1-30 characters. Author: 1-20. Category: up to 10. Publisher: up to 30.")
    print("  Dates      : YYYY-MM-DD, e.g. 2024-03-15 (real calendar dates only).")
    print("  Stock      : a non-negative whole number.")
    print(f"  Cancel     : type {':b'} at any prompt to cancel the current operation.")


def _help_functions():
    print_header("HELP - FUNCTION DESCRIPTIONS")
    print("  Regular users : borrow, return, reserve (queue when out of stock),")
    print("                  view own circulation records, search books, view book status.")
    print("  Administrators: user management, book management (add/edit/delete/list),")
    print("                  circulation management, statistics and charts (PNG in data/charts),")
    print("                  JSON/CSV import and export, backup and restore.")
    print("  Limits        : regular users hold up to 5 books, administrators up to 10.")
    print("                  At most 2 copies of the same book per user. Loan period: 30 days.")


def _help_shortcuts():
    print_header("HELP - SHORTCUT KEYS")
    print("  Enter the number or the letter shown in brackets to select a menu item.")
    print("  0, b, q : go back to the previous menu (or log out / exit at the top level).")
    print("  ?       : show help where the menu offers it.")
    print("  :b      : cancel the current input prompt.")


def show_help():
    run_menu("HELP", [
        ("1", "i", "Input format instructions", _help_inputs),
        ("2", "f", "Function descriptions", _help_functions),
        ("3", "k", "Shortcut keys", _help_shortcuts),
    ], exit_label="Back")


# ----- shared prompts ------------------------------------------------------
def _default_student():
    return auth_service.current_student_id()


def _prompt_student_id(default=None):
    hint = f" [{default}]" if default else ""
    value = read_validated(f"Student ID{hint}: ", validator.validate_student_id,
                           allow_empty=bool(default))
    return value or default


def _prompt_book_id():
    return read_validated("Book ID: ", validator.validate_book_id)


def print_book_table(rows):
    print_rows(rows, ["BookId", "BookName", "Auth", "Category", "Publisher",
                      "PublishTime", "NumStorage", "NumCanBorrow", "NumBookinged"])


# ----- top level -----------------------------------------------------------
def main_menu():
    run_menu(
        "LIBRARY MANAGEMENT SYSTEM - MAIN MENU",
        [
            ("1", "l", "Login", login_flow),
            ("2", "r", "Register new user", register_flow),
            ("3", "i", "System information", show_system_info),
            ("4", "h", "Help", show_help),
        ],
        exit_label="Exit system",
        on_help=show_help,
    )


def login_flow():
    print_header("LOGIN")
    student_id = read_validated("Student ID: ", validator.validate_student_id)
    password = read_password("Password: ")
    ok, message = auth_service.login(student_id, password)
    print_result(ok, message)
    if not ok:
        return
    try:
        if auth_service.is_admin():
            admin_menu()
        else:
            user_menu(exit_label="Logout")
    finally:
        auth_service.logout()
        print("  You have logged out.")


def register_flow():
    print_header("REGISTER NEW USER")
    student_id = read_validated("Student ID (1-20 letters/digits): ", validator.validate_student_id)
    name = read_validated("Name: ", validator.validate_name)
    password = read_password_validated("Password (6-40 characters): ")
    confirm_password = read_password("Confirm password: ")
    if confirm_password != password:
        print_result(False, "Passwords do not match. Registration cancelled.")
        return
    tel = read_validated("Contact (phone/email, Enter to skip): ", validator.validate_tel, allow_empty=True)
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    print_result(ok, message)


def show_system_info():
    print_header("SYSTEM INFORMATION")
    print("  Application   : Library Management System v1.0")
    print(f"  Database mode : {db_mode_manager.mode or 'not selected'}")
    print(f"  Database file : {db_manager.db_path}")
    print(f"  Connection    : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"  Log files     : {FILE_PATHS['operation_log']}")
    print(f"                  {FILE_PATHS['system_log']}")
    print(f"  Backup folder : {FILE_PATHS['backup_dir']}")
    print(f"  Chart folder  : {FILE_PATHS['charts_dir']}")
    try:
        structure = db_manager.get_table_structure()
    except DatabaseError:
        print("  [!] Could not read the table structure.")
        return
    print("  Tables:")
    for table, columns in structure.items():
        print(f"    {table:<10}: {', '.join(c['name'] for c in columns)}")


def user_menu(exit_label="Logout"):
    name = auth_service.current_user.get("Name") if auth_service.current_user else ""
    run_menu(
        f"USER MENU - {name}",
        [
            ("1", "w", "Borrow book", borrow_flow),
            ("2", "t", "Return book", return_flow),
            ("3", "v", "Reserve book", reserve_flow),
            ("4", "c", "My circulation records", my_records_flow),
            ("5", "f", "Search books", search_books_flow),
            ("6", "s", "Book status", book_status_flow),
        ],
        exit_label=exit_label,
    )


def admin_menu():
    name = auth_service.current_user.get("Name") if auth_service.current_user else ""
    run_menu(
        f"ADMINISTRATOR MENU - {name}",
        [
            ("1", "u", "User management", user_management_menu),
            ("2", "k", "Book management", book_management_menu),
            ("3", "m", "Circulation management", circulation_menu),
            ("4", "g", "System statistics and charts", statistics_menu),
            ("5", "d", "Data import / export", data_menu),
            ("6", "p", "Backup and recovery", backup_menu),
            ("7", "r", "Regular user functions", lambda: user_menu(exit_label="Back")),
        ],
        exit_label="Logout",
    )


# ----- regular user functions ----------------------------------------------
def borrow_flow():
    print_header("BORROW BOOK")
    student_id = _prompt_student_id(_default_student())
    book_id = _prompt_book_id()
    ok, message = borrow_service.borrow_book(student_id, book_id)
    print_result(ok, message)


def return_flow():
    print_header("RETURN BOOK")
    student_id = _prompt_student_id(_default_student())
    book_id = _prompt_book_id()
    ok, message = borrow_service.return_book(student_id, book_id)
    print_result(ok, message)


def reserve_flow():
    print_header("RESERVE BOOK")
    print("  Reservations are accepted only for books with no available copies.")
    student_id = _prompt_student_id(_default_student())
    book_id = _prompt_book_id()
    ok, message = borrow_service.reserve_book(student_id, book_id)
    print_result(ok, message)


def my_records_flow():
    print_header("CIRCULATION RECORDS")
    student_id = _prompt_student_id(_default_student())
    records = borrow_service.get_user_records(student_id)
    if records is None:
        print_result(False, "Could not load circulation records.")
        return
    print("\n  [Currently borrowed]")
    print_rows(records["borrowed"], ["BookId", "BookName", "BorrowTime", "DueDate", "Status"])
    print("\n  [Reservations]")
    print_rows(records["reservations"], ["BookId", "BookName", "QueuePosition", "ReservedOn"])
    print("\n  [History - returned]")
    print_rows(records["history"], ["BookId", "BookName", "BorrowTime", "ReturnTime"])


def search_books_flow():
    print_header("SEARCH BOOKS")
    print("  Leave a field empty to skip it. At least one condition is required.")
    title = read_input("Title keyword (fuzzy): ")
    author = read_input("Author (exact): ")
    category = read_input("Category (exact): ")
    publisher = read_input("Publisher (exact): ")
    book_id = read_input("Book ID (exact): ")
    if not any((title, author, category, publisher, book_id)):
        print_result(False, "No search condition entered.")
        return
    results = book_service.search_books(title=title, author=author, category=category,
                                        book_id=book_id, publisher=publisher)
    print(f"\n  {len(results)} book(s) found.")
    print_book_table(results)


def book_status_flow():
    print_header("BOOK STATUS")
    book_id = _prompt_book_id()
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_result(False, "Book not found.")
        return
    print(f"\n  Book ID      : {book['BookId']}")
    for label, key in (("Title", "BookName"), ("Author", "Auth"), ("Category", "Category"),
                       ("Publisher", "Publisher"), ("Publish date", "PublishTime"),
                       ("Total stock", "NumStorage"), ("Available", "NumCanBorrow"),
                       ("Reservations", "NumBookinged")):
        value = book.get(key)
        print(f"  {label:<13}: {'-' if value in (None, '') else value}")
    print("\n  [Current loans]")
    print_rows(borrow_service.get_book_loans(book_id), ["StudentId", "Name", "BorrowTime", "DueDate", "Status"])
    print("\n  [Reservation queue]")
    print_rows(borrow_service.get_book_reservations(book_id),
               ["QueuePosition", "StudentId", "Name", "ReservedOn"])


# ----- book management -----------------------------------------------------
def book_management_menu():
    run_menu("BOOK MANAGEMENT", [
        ("1", "a", "Add book", add_book_flow),
        ("2", "e", "Edit book", edit_book_flow),
        ("3", "x", "Delete book", delete_book_flow),
        ("4", "f", "Search books", search_books_flow),
        ("5", "s", "Book status", book_status_flow),
        ("6", "l", "List all books", list_books_flow),
    ], exit_label="Back")


def add_book_flow():
    print_header("ADD BOOK")
    book_name = read_validated("Title: ", validator.validate_book_title)
    book_id = read_validated("Book ID (ISBN recommended): ", validator.validate_book_id)
    author = read_validated("Author: ", validator.validate_author)
    category = read_validated("Category (optional): ", validator.validate_category, allow_empty=True)
    publisher = read_validated("Publisher (optional): ", validator.validate_publisher, allow_empty=True)
    publish_time = read_validated("Publication date YYYY-MM-DD (optional): ",
                                  validator.validate_optional_date, allow_empty=True)
    stock = read_validated("Stock quantity: ", validator.validate_stock)
    ok, message = book_service.add_book(
        book_name, book_id, author, category or None, publisher or None,
        publish_time or None, validator.parse_int(stock),
    )
    print_result(ok, message)


def edit_book_flow():
    print_header("EDIT BOOK")
    book_id = _prompt_book_id()
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_result(False, "Book not found.")
        return
    print(f"  Current: {book['BookName']} | {book['Auth']} | stock {book['NumStorage']}")
    print("  Press Enter to keep the current value.")
    changes = {}
    value = read_validated("New title: ", validator.validate_book_title, allow_empty=True)
    if value:
        changes["book_name"] = value
    value = read_validated("New author: ", validator.validate_author, allow_empty=True)
    if value:
        changes["auth"] = value
    value = read_validated("New category: ", validator.validate_category, allow_empty=True)
    if value:
        changes["category"] = value
    value = read_validated("New publisher: ", validator.validate_publisher, allow_empty=True)
    if value:
        changes["publisher"] = value
    value = read_validated("New publication date: ", validator.validate_optional_date, allow_empty=True)
    if value:
        changes["publish_time"] = value
    value = read_validated("New stock quantity: ", validator.validate_stock, allow_empty=True)
    if value:
        changes["num_storage"] = validator.parse_int(value)
    if not changes:
        print_result(False, "No changes entered.")
        return
    ok, message = book_service.update_book(book_id, **changes)
    print_result(ok, message)


def delete_book_flow():
    print_header("DELETE BOOK")
    book_id = _prompt_book_id()
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_result(False, "Book not found.")
        return
    print(f"  You are about to delete '{book['BookName']}' (ID {book_id}).")
    if not confirm("Are you sure you want to delete this book?"):
        print("  Deletion cancelled.")
        return
    ok, message = book_service.delete_book(book_id)
    print_result(ok, message)


def list_books_flow():
    print_header("ALL BOOKS")
    books = book_service.get_all_books()
    print(f"  {len(books)} book(s) in total.")
    print_book_table(books)


# ----- user management -----------------------------------------------------
def user_management_menu():
    run_menu("USER MANAGEMENT", [
        ("1", "l", "List all users", list_users_flow),
        ("2", "a", "Add user", register_flow),
        ("3", "e", "Edit user", edit_user_flow),
        ("4", "p", "Change permission (admin / regular)", change_permission_flow),
        ("5", "x", "Delete user", delete_user_flow),
    ], exit_label="Back")


def list_users_flow():
    print_header("ALL USERS")
    users = user_service.get_all_users()
    print(f"  {len(users)} user(s) in total.")
    print_rows(users, ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"])


def edit_user_flow():
    print_header("EDIT USER")
    student_id = _prompt_student_id()
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_result(False, "User not found.")
        return
    print(f"  Name: {user['Name']} | Contact: {user['tel'] or '-'}")
    print("  Press Enter to keep the current value.")
    name = read_validated("New name: ", validator.validate_name, allow_empty=True) or None
    tel = read_validated("New contact: ", validator.validate_tel, allow_empty=True) or None
    password = None
    raw_password = read_password("New password (Enter to keep): ")
    if raw_password:
        ok, error = validator.validate_password(raw_password)
        if not ok:
            print_result(False, error)
            return
        password = raw_password
    if name is None and tel is None and password is None:
        print_result(False, "No changes entered.")
        return
    ok, message = user_service.update_user(student_id, name=name, password=password, tel=tel)
    print_result(ok, message)


def change_permission_flow():
    print_header("CHANGE PERMISSION")
    student_id = _prompt_student_id()
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_result(False, "User not found.")
        return
    currently_admin = int(user["IsAdmin"] or 0) == 1
    target = not currently_admin
    action = "grant administrator rights to" if target else "revoke administrator rights from"
    if not confirm(f"Do you want to {action} {student_id}?"):
        print("  Change cancelled.")
        return
    ok, message = user_service.set_permission(student_id, target)
    print_result(ok, message)


def delete_user_flow():
    print_header("DELETE USER")
    student_id = _prompt_student_id()
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_result(False, "User not found.")
        return
    print(f"  You are about to delete user {student_id} ({user['Name']}).")
    if not confirm("Permanently delete this user account?"):
        print("  Deletion cancelled.")
        return
    ok, message = user_service.delete_user(student_id)
    print_result(ok, message)


# ----- circulation management ----------------------------------------------
def circulation_menu():
    run_menu("CIRCULATION MANAGEMENT", [
        ("1", "w", "Borrow for a user", borrow_flow),
        ("2", "t", "Return for a user", return_flow),
        ("3", "v", "Reserve for a user", reserve_flow),
        ("4", "l", "List all active loans", list_loans_flow),
    ], exit_label="Back")


def list_loans_flow():
    print_header("ACTIVE LOANS")
    loans = borrow_service.list_active_loans()
    print(f"  {len(loans)} active loan(s).")
    print_rows(loans, ["StudentId", "Name", "BookId", "BookName", "BorrowTime", "DueDate", "Status"])


# ----- statistics ----------------------------------------------------------
def statistics_menu():
    run_menu("SYSTEM STATISTICS", [
        ("1", "s", "Summary", show_summary_flow),
        ("2", "l", "Books with low stock", show_low_stock_flow),
        ("3", "f", "Circulation frequency", show_frequency_flow),
        ("4", "c", "Generate charts (PNG)", generate_charts_flow),
    ], exit_label="Back")


def show_summary_flow():
    print_header("SUMMARY")
    summary = stats_service.get_summary()
    if summary is None:
        print_result(False, "Could not load statistics.")
        return
    print(f"  Total books       : {summary['total_books']}")
    print(f"  Total users       : {summary['total_users']}")
    print(f"  Current loans     : {summary['active_loans']}")
    print(f"  Reservations      : {summary['reservations']}")


def show_low_stock_flow():
    print_header("LOW-STOCK BOOKS (stock below 5)")
    print_rows(stats_service.get_low_stock_books(), ["BookName", "BookId", "NumStorage"])


def show_frequency_flow():
    print_header("CIRCULATION FREQUENCY (most circulated first)")
    print_rows(stats_service.get_circulation_frequency(), ["BookId", "BookName", "Times"])
    print("\n  Category distribution:")
    print_rows(stats_service.get_category_distribution(), ["Category", "Total"])


def generate_charts_flow():
    print_header("GENERATE CHARTS")
    paths = stats_service.generate_charts()
    if not paths:
        print_result(False, "No chart was generated (no data or a save error). See logs.")
        return
    for path in paths:
        print_result(True, f"Chart saved: {path}")


# ----- data import / export ------------------------------------------------
def _ask_format(default):
    while True:
        value = (read_input(f"Format csv or json [{default}]: ").lower()) or default
        if value in ("csv", "json"):
            return value
        print("  ! Format must be csv or json.")


def _ask_file_path(default):
    return read_input(f"File path [{default}]: ") or default


def data_menu():
    run_menu("DATA IMPORT / EXPORT", [
        ("1", "u", "Export users", export_users_flow),
        ("2", "o", "Export books", export_books_flow),
        ("3", "i", "Import users (JSON or CSV)", import_users_flow),
        ("4", "m", "Import books (JSON or CSV)", import_books_flow),
    ], exit_label="Back")


def export_users_flow():
    print_header("EXPORT USERS")
    fmt = _ask_format("csv")
    path = _ask_file_path(os.path.join(FILE_PATHS["data_dir"], "exports", f"users.{fmt}"))
    ok, message = data_io_service.export_users(path, fmt)
    print_result(ok, message)


def export_books_flow():
    print_header("EXPORT BOOKS")
    fmt = _ask_format("json")
    path = _ask_file_path(os.path.join(FILE_PATHS["data_dir"], "exports", f"books.{fmt}"))
    ok, message = data_io_service.export_books(path, fmt)
    print_result(ok, message)


def import_users_flow():
    print_header("IMPORT USERS")
    path = read_input("Path to user file (.json or .csv): ")
    if not path:
        print_result(False, "No file path entered.")
        return
    ok, message = data_io_service.import_users(path)
    print_result(ok, message)


def import_books_flow():
    print_header("IMPORT BOOKS")
    path = read_input("Path to book file (.json or .csv): ")
    if not path:
        print_result(False, "No file path entered.")
        return
    ok, message = data_io_service.import_books(path)
    print_result(ok, message)


# ----- backup and recovery -------------------------------------------------
def backup_menu():
    run_menu("BACKUP AND RECOVERY", [
        ("1", "n", "Create backup now", backup_now_flow),
        ("2", "l", "List backups", list_backups_flow),
        ("3", "r", "Restore from backup", restore_flow),
    ], exit_label="Back")


def backup_now_flow():
    print_header("CREATE BACKUP")
    path = backup_service.backup_database(_default_student() or "admin")
    if path:
        print_result(True, f"Backup saved to {path}")
    else:
        print_result(False, "Backup failed. See logs/system.log for details.")


def list_backups_flow():
    print_header("BACKUPS")
    backups = backup_service.list_backups()
    if not backups:
        print("  (no backups found)")
        return
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {os.path.basename(path)}")


def restore_flow():
    print_header("RESTORE FROM BACKUP")
    backups = backup_service.list_backups()
    if not backups:
        print_result(False, "No backups are available.")
        return
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {os.path.basename(path)}")
    choice = read_input("Select the backup number to restore: ")
    if not choice.isdigit() or not 1 <= int(choice) <= len(backups):
        print_result(False, "Invalid backup number.")
        return
    if not confirm("Restoring replaces the current database (a safety backup is made first). Continue?"):
        print("  Restore cancelled.")
        return
    ok = backup_service.restore_database(backups[int(choice) - 1], _default_student() or "admin")
    print_result(ok, "Database restored successfully." if ok
                 else "Restore failed. See logs/system.log for details.")
