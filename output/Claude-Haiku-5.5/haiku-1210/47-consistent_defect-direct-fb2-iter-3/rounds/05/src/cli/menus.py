"""Command-line menus. Permission checks are performed here before calling services."""
import functools

from cli.console import (CANCEL_TOKEN, ExitApplication, Menu, MenuOption, OperationCancelled, ask_field,
                         ask_new_password, confirm, print_table, print_title, read_password, show_result,
                         wait_for_enter)
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.import_export_service import import_export_service
from services.statistics_service import statistics_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.database import init_database
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"), ("Category", "Category"),
    ("Publisher", "Publisher"), ("PublishTime", "Published"), ("NumStorage", "Stock"),
    ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved"),
]


# ---------------------------------------------------------------- decorators and helpers

def login_required(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_logged_in():
            print("Please log in first.")
            return None
        return func(*args, **kwargs)
    return wrapper


def admin_only(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_admin():
            print("Access denied: administrator privileges are required.")
            return None
        return func(*args, **kwargs)
    return wrapper


def _operator_id():
    return auth_service.current_student_id()


def _check_nonempty(value):
    return (bool(str(value).strip()), "This field cannot be empty.")


def _check_role(value):
    return (value in ("0", "1"), "Enter 1 for administrator or 0 for regular user.")


def _role_label(user):
    return "Administrator" if int(user.get("IsAdmin") or 0) == 1 else "Regular user"


def _optional_text(label):
    return ask_field(label, lambda value: (True, ""), optional=True) or None


# ---------------------------------------------------------------- main and session flows

def exit_application():
    raise ExitApplication()


def main_menu():
    Menu("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", [
        MenuOption("1", "l", "Login", login_flow),
        MenuOption("2", "n", "Register a new account", register_flow),
        MenuOption("3", "i", "System information", system_info),
        MenuOption("4", "h", "Help", help_menu),
        MenuOption("5", "x", "Exit system", exit_application),
    ], root=True).run()


def login_flow():
    print_title("LOGIN")
    student_id = ask_field("Student ID", validator.validate_student_id)
    password = read_password(f"Password ({CANCEL_TOKEN} to cancel): ")
    if password.strip().lower() == CANCEL_TOKEN:
        raise OperationCancelled()
    ok, message = auth_service.login(student_id, password)
    show_result(ok, message)
    if not ok:
        return
    try:
        if auth_service.is_admin():
            admin_menu()
        else:
            user_menu()
    finally:
        auth_service.logout()


def register_flow():
    print_title("REGISTER A NEW ACCOUNT")
    student_id = ask_field("Student ID (letters/digits, max 20)", validator.validate_student_id)
    name = ask_field("Name", validator.validate_name)
    password = ask_new_password()
    tel = ask_field("Contact (phone or email)", validator.validate_tel, optional=True)
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    show_result(ok, message)


def system_info():
    print_title("SYSTEM INFORMATION")
    print(f"Database mode: {db_mode_manager.current_mode}")
    init_database(verbose=True)
    print("\nDirectories:")
    for key in ("data_dir", "backup_dir", "charts_dir", "export_dir", "log_dir"):
        print(f"  {key:<12}: {FILE_PATHS[key]}")
    print(f"\nRegistered users: {user_service.count_users()}")
    print(f"Books in catalogue: {book_service.count_books()}")
    wait_for_enter()


def help_menu():
    Menu("HELP", [
        MenuOption("1", "i", "Input format instructions", help_input_formats),
        MenuOption("2", "f", "Function descriptions", help_functions),
        MenuOption("3", "k", "Shortcut keys", help_shortcuts),
        MenuOption("4", "r", "Business rules", help_rules),
    ]).run()


def help_input_formats():
    print_title("INPUT FORMAT INSTRUCTIONS")
    print("  Student ID : 1-20 letters or digits, no special characters")
    print("  Password   : 6-40 characters (stored as an MD5 hash)")
    print("  Name       : 1-20 characters; Chinese and English letters allowed")
    print("  Contact    : phone number or e-mail, up to 30 characters (optional)")
    print("  Book ID    : 1-30 characters; letters, digits and - _ . / (ISBN recommended)")
    print("  Title      : 1-30 characters; Author: 1-20; Category: 1-10; Publisher: 1-30")
    print("  Dates      : YYYY-MM-DD (the date must exist)")
    print("  Quantities : non-negative whole numbers")
    wait_for_enter()


def help_functions():
    print_title("FUNCTION DESCRIPTIONS")
    print("  Regular users : borrow, return, reserve/cancel reservations, query books,")
    print("                  view own circulation history.")
    print("  Administrators: user management, book management, circulation management,")
    print("                  system statistics, data import/export and backup, plus all regular functions.")
    print("  Reservations  : possible only when a book has no copies available; queue order is first-come.")
    wait_for_enter()


def help_shortcuts():
    print_title("SHORTCUT KEYS")
    print("  Enter the number or the letter in brackets next to an option.")
    print("  b  - back to the previous menu")
    print("  ?  - show shortcut keys in any menu")
    print("  /c - cancel the current input at any prompt")
    print("  x  - exit the system (main menu)")
    wait_for_enter()


def help_rules():
    print_title("BUSINESS RULES")
    print("  - A regular user may hold up to 5 books; an administrator up to 10.")
    print("  - Each user may hold at most 2 copies of the same book.")
    print("  - Books with no available copies cannot be borrowed; reserve them instead.")
    print("  - The loan period is 30 days. Returned copies go first to the reservation queue.")
    print("  - Books with circulation records and users with active loans cannot be deleted.")
    wait_for_enter()


# ---------------------------------------------------------------- regular user menu

@login_required
def user_menu():
    user = auth_service.current_user
    Menu(f"USER MENU - {user['Name']} ({user['StudentId']})", [
        MenuOption("1", "o", "Borrow a book", borrow_flow),
        MenuOption("2", "r", "Return a book", return_flow),
        MenuOption("3", "v", "Reserve a book", reserve_flow),
        MenuOption("4", "c", "Cancel a reservation", cancel_reservation_flow),
        MenuOption("5", "s", "Query books", query_menu),
        MenuOption("6", "m", "My circulation history", my_history),
    ]).run()


@login_required
def borrow_flow():
    print_title("BORROW A BOOK")
    book_id = ask_field("Book ID", validator.validate_book_id)
    ok, message = borrow_service.borrow_book(_operator_id(), book_id)
    show_result(ok, message)


@login_required
def return_flow():
    print_title("RETURN A BOOK")
    book_id = ask_field("Book ID", validator.validate_book_id)
    ok, message = borrow_service.return_book(_operator_id(), book_id)
    show_result(ok, message)


@login_required
def reserve_flow():
    print_title("RESERVE A BOOK")
    book_id = ask_field("Book ID", validator.validate_book_id)
    ok, message = borrow_service.reserve_book(_operator_id(), book_id)
    show_result(ok, message)


@login_required
def cancel_reservation_flow():
    print_title("CANCEL A RESERVATION")
    book_id = ask_field("Book ID", validator.validate_book_id)
    ok, message = borrow_service.cancel_reservation(_operator_id(), book_id)
    show_result(ok, message)


@login_required
def my_history():
    history = borrow_service.get_user_history(_operator_id())
    print_title("MY CIRCULATION HISTORY")
    print("\n--- Currently borrowed ---")
    print_table(history["current"], [("BookId", "Book ID"), ("BookName", "Title"),
                                     ("BorrowTime", "Borrowed"), ("DueDate", "Due date"),
                                     ("Status", "Status")])
    print("\n--- Reservations ---")
    print_table(history["reservations"], [("BookId", "Book ID"), ("BookName", "Title"),
                                          ("QueueNumber", "Queue #")])
    print("\n--- Past records (returned) ---")
    print_table(history["past"], [("BookId", "Book ID"), ("BookName", "Title"),
                                  ("BorrowTime", "Borrowed"), ("ReturnTime", "Returned")])
    wait_for_enter()


def query_menu():
    Menu("QUERY MENU", [
        MenuOption("1", "s", "Search books (multi-condition)", search_books_flow),
        MenuOption("2", "d", "Book status and circulation", book_status_flow),
    ]).run()


def search_books_flow():
    print_title("SEARCH BOOKS")
    print("Leave a field blank to skip it. All filled-in conditions must match.")
    title = ask_field("Title keyword (partial match)", validator.validate_book_name, optional=True)
    author = ask_field("Author (exact match)", validator.validate_author, optional=True)
    category = ask_field("Category (exact match)", validator.validate_category, optional=True)
    book_id = ask_field("Book ID (exact match)", validator.validate_book_id, optional=True)
    publisher = ask_field("Publisher (exact match)", validator.validate_publisher, optional=True)
    if not any((title, author, category, book_id, publisher)):
        show_result(False, "Enter at least one search condition.")
        return
    results = book_service.search_books(title=title or None, author=author or None,
                                        category=category or None, book_id=book_id or None,
                                        publisher=publisher or None)
    print_table(results, BOOK_COLUMNS)
    print(f"{len(results)} book(s) found.")
    wait_for_enter()


def book_status_flow():
    print_title("BOOK STATUS")
    book_id = ask_field("Book ID", validator.validate_book_id)
    status = borrow_service.get_book_status(book_id)
    if status is None:
        show_result(False, "Book not found.")
        return
    book = status["book"]
    print(f"\nTitle      : {book['BookName']}")
    print(f"Book ID    : {book['BookId']}")
    print(f"Author     : {book['Auth']}")
    print(f"Category   : {book['Category'] or '-'}")
    print(f"Publisher  : {book['Publisher'] or '-'}")
    print(f"Published  : {book['PublishTime'] or '-'}")
    print(f"Stock      : {book['NumStorage']} total, {book['NumCanBorrow']} available")
    print(f"Reserved   : {book['NumBookinged']} in queue")
    if auth_service.is_admin():
        print("\nActive loans:")
        print_table(status["loans"], [("StudentId", "Student ID"), ("Name", "Name"),
                                      ("BorrowTime", "Borrowed")])
        print("\nReservation queue:")
        print_table(status["reservations"], [("QueueNumber", "Queue #"), ("StudentId", "Student ID"),
                                             ("Name", "Name")])
    else:
        print(f"Active loans: {len(status['loans'])}")
    wait_for_enter()


# ---------------------------------------------------------------- administrator menu

@admin_only
def admin_menu():
    user = auth_service.current_user
    Menu(f"ADMINISTRATOR MENU - {user['Name']} ({user['StudentId']})", [
        MenuOption("1", "u", "User management", user_management_menu),
        MenuOption("2", "k", "Book management", book_management_menu),
        MenuOption("3", "c", "Circulation management", circulation_management_menu),
        MenuOption("4", "t", "System statistics", statistics_menu),
        MenuOption("5", "d", "Data import/export and backup", data_menu),
        MenuOption("6", "p", "Regular user functions", user_menu),
    ]).run()


@admin_only
def user_management_menu():
    Menu("USER MANAGEMENT", [
        MenuOption("1", "l", "List all users", list_users),
        MenuOption("2", "a", "Add user", admin_add_user_flow),
        MenuOption("3", "v", "View user details", view_user_flow),
        MenuOption("4", "u", "Update user information", update_user_flow),
        MenuOption("5", "r", "Change user role", change_role_flow),
        MenuOption("6", "d", "Delete user", delete_user_flow),
    ]).run()


@admin_only
def list_users():
    users = user_service.get_all_users()
    for user in users:
        user["Role"] = _role_label(user)
    print_title("ALL USERS")
    print_table(users, [("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
                        ("tel", "Contact"), ("CreateTime", "Created")])
    wait_for_enter()


@admin_only
def admin_add_user_flow():
    print_title("ADD USER")
    student_id = ask_field("Student ID", validator.validate_student_id)
    name = ask_field("Name", validator.validate_name)
    password = ask_new_password()
    tel = ask_field("Contact (phone or email)", validator.validate_tel, optional=True)
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    show_result(ok, message)
    if ok and input("Grant administrator role? (y/N): ").strip().lower() == "y":
        granted, role_message = user_service.set_user_role(student_id, True)
        show_result(granted, role_message)


@admin_only
def view_user_flow():
    student_id = ask_field("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        show_result(False, "User not found.")
        return
    history = borrow_service.get_user_history(user["StudentId"])
    print_title(f"USER: {user['StudentId']}")
    print(f"Name      : {user['Name']}")
    print(f"Role      : {_role_label(user)}")
    print(f"Contact   : {user['tel'] or '-'}")
    print(f"Created   : {user['CreateTime']}")
    print(f"Books on loan: {len(history['current'])}   Reservations: {len(history['reservations'])}")
    wait_for_enter()


@admin_only
def update_user_flow():
    print_title("UPDATE USER")
    student_id = ask_field("Student ID to update", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        show_result(False, "User not found.")
        return
    print(f"Current: {user['Name']} | {_role_label(user)} | {user['tel'] or '-'}")
    print("Leave a field blank to keep its current value.")
    name = ask_field("New name", validator.validate_name, optional=True)
    tel = ask_field("New contact", validator.validate_tel, optional=True)
    password = None
    if input("Change password? (y/N): ").strip().lower() == "y":
        password = ask_new_password()
    ok, message = user_service.update_user(user["StudentId"], name=name or None,
                                           password=password, tel=tel or None)
    show_result(ok, message)


@admin_only
def change_role_flow():
    print_title("CHANGE USER ROLE")
    student_id = ask_field("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        show_result(False, "User not found.")
        return
    if user["StudentId"] == _operator_id():
        show_result(False, "You cannot change your own role.")
        return
    print(f"Current role: {_role_label(user)}")
    choice = ask_field("New role: 1 = Administrator, 0 = Regular user", _check_role)
    ok, message = user_service.set_user_role(user["StudentId"], choice == "1")
    show_result(ok, message)


@admin_only
def delete_user_flow():
    print_title("DELETE USER")
    student_id = ask_field("Student ID to delete", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        show_result(False, "User not found.")
        return
    if user["StudentId"] == _operator_id():
        show_result(False, "You cannot delete the account you are logged in with.")
        return
    if not confirm(f"Delete user {user['StudentId']} ({user['Name']}) and their circulation history?"):
        print("Deletion cancelled.")
        return
    ok, message = user_service.delete_user(user["StudentId"])
    show_result(ok, message)


@admin_only
def book_management_menu():
    Menu("BOOK MANAGEMENT", [
        MenuOption("1", "a", "Add book", add_book_flow),
        MenuOption("2", "v", "View book details", book_status_flow),
        MenuOption("3", "u", "Update book", update_book_flow),
        MenuOption("4", "d", "Delete book", delete_book_flow),
        MenuOption("5", "s", "Search books (multi-condition)", search_books_flow),
        MenuOption("6", "l", "List all books", list_books),
    ]).run()


@admin_only
def add_book_flow():
    print_title("ADD BOOK")
    title = ask_field("Book title", validator.validate_book_name)
    book_id = ask_field("Book ID (ISBN recommended)", validator.validate_book_id)
    author = ask_field("Author", validator.validate_author)
    category = ask_field("Category", validator.validate_category, optional=True)
    publisher = ask_field("Publisher", validator.validate_publisher, optional=True)
    publish_date = ask_field("Publication date (YYYY-MM-DD)", validator.validate_date, optional=True)
    stock = ask_field("Stock quantity", validator.validate_non_negative_int)
    ok, message = book_service.add_book(title, book_id, author, category or None, publisher or None,
                                        publish_date or None, int(stock))
    show_result(ok, message)


@admin_only
def update_book_flow():
    print_title("UPDATE BOOK")
    book_id = ask_field("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        show_result(False, "Book not found.")
        return
    print(f"Current: '{book['BookName']}' by {book['Auth']} | stock {book['NumStorage']}, "
          f"available {book['NumCanBorrow']}, reserved {book['NumBookinged']}")
    print("Leave a field blank to keep its current value.")
    title = ask_field("New title", validator.validate_book_name, optional=True)
    author = ask_field("New author", validator.validate_author, optional=True)
    category = ask_field("New category", validator.validate_category, optional=True)
    publisher = ask_field("New publisher", validator.validate_publisher, optional=True)
    publish_date = ask_field("New publication date (YYYY-MM-DD)", validator.validate_date, optional=True)
    stock = ask_field("New stock quantity", validator.validate_non_negative_int, optional=True)
    ok, message = book_service.update_book(
        book["BookId"],
        book_name=title or None,
        auth=author or None,
        category=category or None,
        publisher=publisher or None,
        publish_time=publish_date or None,
        num_storage=stock or None,
    )
    show_result(ok, message)


@admin_only
def delete_book_flow():
    print_title("DELETE BOOK")
    book_id = ask_field("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        show_result(False, "Book not found.")
        return
    if not confirm(f"Delete book '{book['BookName']}' ({book['BookId']})?"):
        print("Deletion cancelled.")
        return
    ok, message = book_service.delete_book(book["BookId"])
    show_result(ok, message)


@admin_only
def list_books():
    print_title("ALL BOOKS")
    print_table(book_service.get_all_books(), BOOK_COLUMNS)
    wait_for_enter()


@admin_only
def circulation_management_menu():
    Menu("CIRCULATION MANAGEMENT", [
        MenuOption("1", "a", "List active loans (all users)", list_active_loans),
        MenuOption("2", "q", "List reservation queues", list_reservations),
        MenuOption("3", "o", "Borrow a book for a student", admin_borrow_flow),
        MenuOption("4", "r", "Return a book for a student", admin_return_flow),
        MenuOption("5", "c", "Cancel a reservation for a student", admin_cancel_flow),
    ]).run()


@admin_only
def list_active_loans():
    print_title("ACTIVE LOANS")
    print_table(borrow_service.list_active_loans(), [
        ("StudentId", "Student ID"), ("Name", "Name"), ("BookId", "Book ID"), ("BookName", "Title"),
        ("BorrowTime", "Borrowed"), ("DueDate", "Due date"), ("Status", "Status")])
    wait_for_enter()


@admin_only
def list_reservations():
    print_title("RESERVATION QUEUES")
    print_table(borrow_service.list_reservations(), [
        ("BookId", "Book ID"), ("BookName", "Title"), ("QueueNumber", "Queue #"),
        ("StudentId", "Student ID"), ("Name", "Name")])
    wait_for_enter()


@admin_only
def admin_borrow_flow():
    print_title("BORROW FOR A STUDENT")
    student_id = ask_field("Student ID", validator.validate_student_id)
    book_id = ask_field("Book ID", validator.validate_book_id)
    ok, message = borrow_service.borrow_book(student_id, book_id)
    show_result(ok, message)


@admin_only
def admin_return_flow():
    print_title("RETURN FOR A STUDENT")
    student_id = ask_field("Student ID", validator.validate_student_id)
    book_id = ask_field("Book ID", validator.validate_book_id)
    ok, message = borrow_service.return_book(student_id, book_id)
    show_result(ok, message)


@admin_only
def admin_cancel_flow():
    print_title("CANCEL RESERVATION FOR A STUDENT")
    student_id = ask_field("Student ID", validator.validate_student_id)
    book_id = ask_field("Book ID", validator.validate_book_id)
    ok, message = borrow_service.cancel_reservation(student_id, book_id)
    show_result(ok, message)


@admin_only
def statistics_menu():
    Menu("SYSTEM STATISTICS", [
        MenuOption("1", "o", "Overview (totals, loans, reservations)", show_overview),
        MenuOption("2", "l", "Books with insufficient stock", show_low_stock),
        MenuOption("3", "f", "Circulation frequency", show_frequency),
        MenuOption("4", "g", "Generate statistical charts (PNG)", generate_charts_flow),
    ]).run()


@admin_only
def show_overview():
    overview = statistics_service.get_overview()
    print_title("SYSTEM OVERVIEW")
    print(f"  Total books      : {overview['total_books']}")
    print(f"  Total users      : {overview['total_users']}")
    print(f"  Current loans    : {overview['active_loans']}")
    print(f"  Reservations     : {overview['reservations']}")
    wait_for_enter()


@admin_only
def show_low_stock():
    print_title(f"BOOKS WITH INSUFFICIENT STOCK (available < {LOW_STOCK_THRESHOLD})")
    print_table(statistics_service.get_low_stock_books(), [
        ("BookId", "Book ID"), ("BookName", "Title"), ("CurrentStock", "Current stock")])
    wait_for_enter()


@admin_only
def show_frequency():
    print_title("CIRCULATION FREQUENCY")
    print_table(statistics_service.get_circulation_frequency(), [
        ("BookId", "Book ID"), ("BookName", "Title"), ("Frequency", "Times circulated")])
    wait_for_enter()


@admin_only
def generate_charts_flow():
    print_title("GENERATE CHARTS")
    paths = statistics_service.generate_charts()
    if not paths:
        show_result(False, "No chart was generated (no data or a rendering error; see logs/system.log).")
    for path in paths:
        show_result(True, f"Chart saved: {path}")
    wait_for_enter()


@admin_only
def data_menu():
    Menu("DATA IMPORT/EXPORT AND BACKUP", [
        MenuOption("1", "u", "Export users (CSV)", export_users_flow),
        MenuOption("2", "j", "Export books (JSON)", export_books_flow),
        MenuOption("3", "i", "Import users (JSON or CSV)", import_users_flow),
        MenuOption("4", "m", "Import books (JSON or CSV)", import_books_flow),
        MenuOption("5", "p", "Create backup now", backup_now_flow),
        MenuOption("6", "l", "List backups", list_backups_flow),
        MenuOption("7", "r", "Restore database from backup", restore_flow),
        MenuOption("8", "c", "Clean up old chart files", cleanup_charts_flow),
    ]).run()


@admin_only
def export_users_flow():
    path = import_export_service.export_users_csv()
    if path:
        show_result(True, f"Users exported to {path}")
    else:
        show_result(False, "Export failed. See logs/system.log for details.")


@admin_only
def export_books_flow():
    path = import_export_service.export_books_json()
    if path:
        show_result(True, f"Books exported to {path}")
    else:
        show_result(False, "Export failed. See logs/system.log for details.")


@admin_only
def import_users_flow():
    path = ask_field("Path to user file (.json or .csv)", _check_nonempty)
    ok, message = import_export_service.import_users(path)
    show_result(ok, message)


@admin_only
def import_books_flow():
    path = ask_field("Path to book file (.json or .csv)", _check_nonempty)
    ok, message = import_export_service.import_books(path)
    show_result(ok, message)


@admin_only
def backup_now_flow():
    path = backup_service.backup_database()
    if path:
        show_result(True, f"Backup created: {path}")
    else:
        show_result(False, "Backup failed. See logs/system.log for details.")


@admin_only
def list_backups_flow():
    print_title("BACKUPS")
    backups = backup_service.list_backups()
    if not backups:
        print("  (no backups found)")
    for path in backups:
        print(f"  {path}")
    wait_for_enter()


@admin_only
def restore_flow():
    path = ask_field("Path to backup file (.db)", _check_nonempty)
    if not confirm("Restore the database from this backup? Current data will be replaced "
                   "(a safety backup is created first)."):
        print("Restore cancelled.")
        return
    ok = backup_service.restore_database(path)
    show_result(ok, "Database restored successfully." if ok else "Restore failed. See logs/system.log.")


@admin_only
def cleanup_charts_flow():
    removed = chart_generator.remove_old_charts(max_age_days=30)
    show_result(True, f"Removed {removed} chart file(s) older than 30 days.")


__all__ = ["main_menu", "CANCEL_TOKEN"]
