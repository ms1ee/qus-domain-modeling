"""Command-line menus and interactive flows."""
import functools

from cli.console import (
    Menu,
    MenuItem,
    ask,
    ask_password,
    ask_valid,
    confirm,
    print_header,
    print_table,
)
from config.database_mode import db_mode_manager
from config.settings import AUTO_BACKUP_INTERVAL_SECONDS, BORROW_LIMIT_ADMIN, BORROW_LIMIT_USER, FILE_PATHS, LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_service import data_service
from services.query_service import query_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.database import describe_database
from utils.validators import validator

USER_COLUMNS = [("StudentId", "Student ID", 20), ("Name", "Name", 20), ("Role", "Role", 14),
                ("tel", "Contact", 22), ("CreateTime", "Created", 19)]
BOOK_COLUMNS = [("BookId", "Book ID", 16), ("BookName", "Title", 28), ("Auth", "Author", 14),
                ("Category", "Category", 10), ("Publisher", "Publisher", 16),
                ("PublishTime", "Published", 10), ("NumStorage", "Stock", 6),
                ("NumCanBorrow", "Available", 9), ("NumBookinged", "Reserved", 8)]
LOAN_COLUMNS = [("StudentId", "Student ID", 12), ("BookId", "Book ID", 14),
                ("BookName", "Title", 26), ("BorrowTime", "Borrowed", 10),
                ("DueDate", "Due date", 10), ("Status", "Status", 9)]
RESERVATION_COLUMNS = [("BookId", "Book ID", 14), ("BookName", "Title", 26),
                       ("StudentId", "Student ID", 12), ("QueueNumber", "Queue #", 8)]
HISTORY_COLUMNS = [("BookId", "Book ID", 14), ("BookName", "Title", 26),
                   ("BorrowTime", "Borrowed", 10), ("ReturnTime", "Returned", 10)]


def _guard(check):
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            ok, message = check()
            if not ok:
                print(f"Access denied: {message}")
                return None
            return func(*args, **kwargs)
        return wrapper
    return decorator


login_required = _guard(auth_service.require_login)
admin_required = _guard(auth_service.require_admin)


def _show_result(result):
    ok, message = result
    print(("[OK] " if ok else "[FAILED] ") + message)


def _non_empty(value):
    return (bool(value), "This field cannot be empty.")


def _ask_update(label, checker, optional=False):
    """Ask for an updated value. Enter keeps the current value (returns None)."""
    hint = ", '-' clears" if optional else ""
    while True:
        value = ask(f"{label} (Enter = keep{hint}): ")
        if value == "":
            return None
        if value == "-" and optional:
            return ""
        ok, message = checker(value)
        if ok:
            return value
        print(f"Error: {message}")


def _prompt_student_id():
    return ask_valid("Student ID (or 'cancel'): ", validator.validate_student_id)


def _prompt_book_id():
    return ask_valid("Book ID (or 'cancel'): ", validator.validate_book_id)


# ---------------------------------------------------------------- main menu

def show_main_menu():
    menu = Menu("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", [
        MenuItem("1", "l", "Login", login_flow),
        MenuItem("2", "r", "Register a new account", register_flow),
        MenuItem("3", "i", "System information", show_system_info),
        MenuItem("4", "h", "Help", show_help_menu),
    ], back_label="Exit system")
    menu.run()


def login_flow():
    print_header("LOGIN")
    student_id = _prompt_student_id()
    if student_id is None:
        return
    password = ask_valid("Password: ", _non_empty, secret=True, allow_cancel=False)
    if password is None:
        return
    ok, message = auth_service.login(student_id, password)
    print(message)
    if not ok:
        return
    try:
        if auth_service.is_admin():
            show_admin_menu()
        else:
            show_user_menu()
    finally:
        auth_service.logout()
        print("You have logged out.")


def register_flow():
    print_header("USER REGISTRATION")
    print("Type 'cancel' at any prompt to abort.")
    student_id = ask_valid("Student ID (1-20 letters/digits): ", validator.validate_student_id)
    if student_id is None:
        return
    name = ask_valid("Name: ", validator.validate_name)
    if name is None:
        return
    password = ask_valid("Password (6-32 characters): ", validator.validate_password,
                         secret=True, allow_cancel=False)
    if password is None:
        return
    confirmation = ask_password("Confirm password: ")
    if confirmation != password:
        print("Error: Passwords do not match. Registration cancelled.")
        return
    tel = ask_valid("Contact phone/email (optional): ", validator.validate_tel, optional=True)
    if tel is None:
        return
    _show_result(user_service.register_user(student_id, name, password, tel or None))


def show_system_info():
    info = describe_database()
    print_header("SYSTEM INFORMATION")
    print(f"Database mode  : {db_mode_manager.current_mode}")
    print(f"Database file  : {info['db_path']}")
    print(f"Connection     : {'OK' if info['connected'] else 'FAILED'}")
    for table, columns in info["tables"].items():
        print(f"\nTable '{table}' ({len(columns)} columns):")
        for column in columns:
            flags = []
            if column["pk"]:
                flags.append("PRIMARY KEY")
            if column["notnull"]:
                flags.append("NOT NULL")
            print(f"  - {column['name']:<14} {str(column['type'] or ''):<14} {' '.join(flags)}")
    print("\nData directory : " + FILE_PATHS["data_dir"])
    print("Backup directory: " + FILE_PATHS["backup_dir"])
    print("Charts directory: " + FILE_PATHS["charts_dir"])
    print("Log file       : " + FILE_PATHS["log_file"])


def show_help_menu():
    menu = Menu("HELP", [
        MenuItem("1", "i", "Input format instructions", _help_input),
        MenuItem("2", "f", "Function descriptions", _help_functions),
        MenuItem("3", "k", "Shortcut keys", _help_shortcuts),
        MenuItem("4", "r", "Business rules", _help_rules),
    ], back_label="Back to main menu")
    menu.run()


def _help_input():
    print_header("INPUT FORMAT INSTRUCTIONS")
    print("Student ID : 1-20 letters or digits, no spaces or symbols (e.g. 2024001, admin).")
    print("Password   : 6-32 characters; alphanumeric recommended.")
    print("Name       : 1-20 characters, Chinese or English letters, spaces . ' -")
    print("Contact    : optional, up to 30 characters (phone number or email).")
    print("Book ID    : 1-30 letters, digits or hyphens (ISBN style recommended).")
    print("Title      : 1-30 characters.   Author: 1-20 characters.")
    print("Category   : optional, up to 10 characters.   Publisher: optional, up to 30.")
    print("Date       : YYYY-MM-DD (e.g. 2023-09-01); the date must exist.")
    print("Stock      : non-negative whole number.")
    print("Type 'cancel' at most prompts to abort the current operation.")


def _help_functions():
    print_header("FUNCTION DESCRIPTIONS")
    print("Regular users : borrow, return, reserve/cancel reservation, query records and books.")
    print("Administrators: user management, book management, circulation management,")
    print("                system statistics and charts, data import/export and backup,")
    print("                plus all regular user functions.")
    print(f"Borrowing limit: {BORROW_LIMIT_USER} books (users), {BORROW_LIMIT_ADMIN} books (admins).")
    print(f"Loan period    : {LOAN_PERIOD_DAYS} days.")


def _help_shortcuts():
    print_header("SHORTCUT KEYS")
    print("Each menu lists a number and a letter shortcut for every option.")
    print("Type the number or the letter, then press Enter.")
    print("Type 0 to go back to the previous menu (or exit from the main menu).")
    print("Type ? inside any menu to list its shortcut keys.")


def _help_rules():
    print_header("BUSINESS RULES")
    print("- You must be logged in to borrow, return or reserve books.")
    print("- A book with no available copies cannot be borrowed; you may reserve it instead.")
    print("- You cannot borrow the same book twice at the same time.")
    print("- Reservations form a queue; reserved copies go to the queue in order.")
    print("- Books with circulation records cannot be deleted; users with loans cannot be deleted.")
    print(f"- Books with fewer than {LOW_STOCK_THRESHOLD} copies appear in the low-stock report.")


# ---------------------------------------------------------------- user menu

def show_user_menu():
    operator = auth_service.current_user.name if auth_service.is_logged_in() else "-"
    menu = Menu(f"USER MENU - {operator}", [
        MenuItem("1", "b", "Borrow a book", borrow_flow),
        MenuItem("2", "t", "Return a book", return_flow),
        MenuItem("3", "v", "Reserve a book", reserve_flow),
        MenuItem("4", "c", "Cancel a reservation", cancel_reservation_flow),
        MenuItem("5", "q", "Query (my records, book search, book status)", show_query_menu),
    ], back_label="Logout")
    menu.run()


def show_query_menu():
    menu = Menu("QUERY", [
        MenuItem("1", "m", "My circulation records", show_my_records),
        MenuItem("2", "s", "Search books", show_book_search_menu),
        MenuItem("3", "d", "Book status (details and circulation)", show_book_status_flow),
    ], back_label="Back")
    menu.run()


@login_required
def show_my_records():
    student_id = auth_service.current_user.student_id
    records = query_service.get_user_records(student_id)
    print_header("MY CIRCULATION RECORDS")
    print("Currently borrowed:")
    print_table(records["current"], LOAN_COLUMNS)
    print("\nReservations:")
    print_table(records["reservations"], RESERVATION_COLUMNS)
    print("\nPast returns:")
    print_table(records["history"], HISTORY_COLUMNS)


@login_required
def borrow_flow():
    print_header("BORROW A BOOK")
    book_id = _prompt_book_id()
    if book_id is None:
        return
    _show_result(borrow_service.borrow_book(auth_service.current_user.student_id, book_id))


@login_required
def return_flow():
    print_header("RETURN A BOOK")
    book_id = _prompt_book_id()
    if book_id is None:
        return
    _show_result(borrow_service.return_book(auth_service.current_user.student_id, book_id))


@login_required
def reserve_flow():
    print_header("RESERVE A BOOK")
    book_id = _prompt_book_id()
    if book_id is None:
        return
    _show_result(borrow_service.reserve_book(auth_service.current_user.student_id, book_id))


@login_required
def cancel_reservation_flow():
    print_header("CANCEL A RESERVATION")
    book_id = _prompt_book_id()
    if book_id is None:
        return
    _show_result(borrow_service.cancel_reservation(auth_service.current_user.student_id, book_id))


@login_required
def show_book_status_flow():
    book_id = _prompt_book_id()
    if book_id is None:
        return
    status = query_service.get_book_status(book_id)
    if status is None:
        print(f"Book '{book_id}' was not found.")
        return
    book = status["book"]
    print_header(f"BOOK STATUS: {book.book_name}")
    print(f"Book ID     : {book.book_id}")
    print(f"Author      : {book.author}")
    print(f"Category    : {book.category or '-'}")
    print(f"Publisher   : {book.publisher or '-'}")
    print(f"Published   : {book.publish_time or '-'}")
    print(f"Stock       : {book.num_storage}")
    print(f"Available   : {book.num_can_borrow}")
    print(f"On loan     : {book.on_loan}")
    print(f"Reserved    : {book.num_booked}")
    print("\nActive loans:")
    print_table(status["active_loans"], LOAN_COLUMNS)
    print("\nReservation queue:")
    print_table(status["reservations"], RESERVATION_COLUMNS)
    print(f"\nCompleted circulation records: {status['history_count']}")


def _run_search(prompt, finder):
    keyword = ask_valid(prompt, _non_empty)
    if keyword is None:
        return
    books = finder(keyword)
    print(f"\n{len(books)} book(s) found.")
    print_table([book.to_dict() for book in books], BOOK_COLUMNS)


def _search_by_id():
    book_id = _prompt_book_id()
    if book_id is None:
        return
    print_table([b.to_dict() for b in book_service.search_by_id(book_id)], BOOK_COLUMNS)


def show_book_search_menu():
    menu = Menu("BOOK SEARCH", [
        MenuItem("1", "t", "Title (fuzzy match)",
                 lambda: _run_search("Title keyword: ", book_service.search_by_title)),
        MenuItem("2", "a", "Author (exact match)",
                 lambda: _run_search("Author name: ", book_service.search_by_author)),
        MenuItem("3", "c", "Category",
                 lambda: _run_search("Category: ", book_service.search_by_category)),
        MenuItem("4", "i", "Book ID (exact match)", _search_by_id),
        MenuItem("5", "p", "Publisher",
                 lambda: _run_search("Publisher name: ", book_service.search_by_publisher)),
    ], back_label="Back")
    menu.run()


# ---------------------------------------------------------------- admin menu

def show_admin_menu():
    menu = Menu(f"ADMINISTRATOR MENU - {auth_service.current_user.name}", [
        MenuItem("1", "u", "User management", show_user_management),
        MenuItem("2", "k", "Book management", show_book_management),
        MenuItem("3", "c", "Circulation management", show_circulation_management),
        MenuItem("4", "s", "System statistics", show_statistics),
        MenuItem("5", "d", "Data import/export and backup", show_data_management),
        MenuItem("6", "f", "Regular user functions", show_user_menu),
    ], back_label="Logout")
    menu.run()


def show_user_management():
    menu = Menu("USER MANAGEMENT", [
        MenuItem("1", "l", "List all users", list_users_flow),
        MenuItem("2", "a", "Add a user", add_user_flow),
        MenuItem("3", "e", "Update user information", update_user_flow),
        MenuItem("4", "d", "Delete a user", delete_user_flow),
        MenuItem("5", "r", "Change user role (permissions)", set_role_flow),
    ], back_label="Back")
    menu.run()


@admin_required
def list_users_flow():
    users = user_service.get_all_users()
    print_table([u.to_dict() for u in users], USER_COLUMNS)


@admin_required
def add_user_flow():
    register_flow()


@admin_required
def update_user_flow():
    print_header("UPDATE USER")
    student_id = _prompt_student_id()
    if student_id is None:
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("User not found.")
        return
    print_table([user.to_dict()], USER_COLUMNS)
    name = _ask_update("New name", validator.validate_name)
    password = None
    new_password = ask_password("New password (Enter = keep): ")
    if new_password != "":
        ok, message = validator.validate_password(new_password)
        if not ok:
            print(f"Error: {message}. Password unchanged.")
        else:
            password = new_password
    tel = _ask_update("New contact", validator.validate_tel, optional=True)
    _show_result(user_service.update_user(student_id, name=name, password=password, tel=tel))


@admin_required
def delete_user_flow():
    print_header("DELETE USER")
    student_id = _prompt_student_id()
    if student_id is None:
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("User not found.")
        return
    print_table([user.to_dict()], USER_COLUMNS)
    if not confirm(f"Permanently delete user '{student_id}'?"):
        print("Deletion cancelled.")
        return
    _show_result(user_service.delete_user(student_id))


@admin_required
def set_role_flow():
    student_id = _prompt_student_id()
    if student_id is None:
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("User not found.")
        return
    print(f"Current role of '{student_id}': {user.role_name}")
    answer = ask("Enter 1 for Administrator, 0 for Regular User (blank = cancel): ")
    if answer not in ("0", "1"):
        print("No change made.")
        return
    _show_result(user_service.set_user_role(student_id, answer == "1"))


def show_book_management():
    menu = Menu("BOOK MANAGEMENT", [
        MenuItem("1", "a", "Add a book", add_book_flow),
        MenuItem("2", "e", "Update book information", update_book_flow),
        MenuItem("3", "d", "Delete a book", delete_book_flow),
        MenuItem("4", "s", "Search books", show_book_search_menu),
        MenuItem("5", "l", "List all books", list_books_flow),
        MenuItem("6", "t", "Book status", show_book_status_flow),
    ], back_label="Back")
    menu.run()


@admin_required
def add_book_flow():
    print_header("ADD NEW BOOK")
    print("Type 'cancel' at any prompt to abort.")
    book_id = ask_valid("Book ID (letters, digits, hyphens): ", validator.validate_book_id)
    if book_id is None:
        return
    if book_service.get_book_by_id(book_id) is not None:
        print("Error: This Book ID already exists.")
        return
    title = ask_valid("Title: ", validator.validate_book_name)
    if title is None:
        return
    author = ask_valid("Author: ", validator.validate_author)
    if author is None:
        return
    category = ask_valid("Category (optional): ", validator.validate_category, optional=True)
    if category is None:
        return
    publisher = ask_valid("Publisher (optional): ", validator.validate_publisher, optional=True)
    if publisher is None:
        return
    publish_time = ask_valid("Publication date YYYY-MM-DD (optional): ",
                             validator.validate_date, optional=True)
    if publish_time is None:
        return
    stock = ask_valid("Stock quantity (non-negative integer): ", validator.validate_stock)
    if stock is None:
        return
    _show_result(book_service.add_book(title, book_id, author, category or None,
                                       publisher or None, publish_time or None, stock))


@admin_required
def update_book_flow():
    print_header("UPDATE BOOK")
    book_id = _prompt_book_id()
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("Book not found.")
        return
    print_table([book.to_dict()], BOOK_COLUMNS)
    title = _ask_update("New title", validator.validate_book_name)
    author = _ask_update("New author", validator.validate_author)
    category = _ask_update("New category", validator.validate_category, optional=True)
    publisher = _ask_update("New publisher", validator.validate_publisher, optional=True)
    publish_time = _ask_update("New publication date YYYY-MM-DD", validator.validate_date,
                               optional=True)
    stock = _ask_update("New stock quantity", validator.validate_stock)
    _show_result(book_service.update_book(
        book_id, book_name=title, auth=author, category=category, publisher=publisher,
        publish_time=publish_time, num_storage=stock))


@admin_required
def delete_book_flow():
    print_header("DELETE BOOK")
    book_id = _prompt_book_id()
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("Book not found.")
        return
    print_table([book.to_dict()], BOOK_COLUMNS)
    if not confirm(f"Permanently delete '{book.book_name}' ({book_id})?"):
        print("Deletion cancelled.")
        return
    _show_result(book_service.delete_book(book_id))


@admin_required
def list_books_flow():
    print_table([b.to_dict() for b in book_service.get_all_books()], BOOK_COLUMNS)


def show_circulation_management():
    menu = Menu("CIRCULATION MANAGEMENT", [
        MenuItem("1", "l", "List active loans (with overdue status)", list_loans_flow),
        MenuItem("2", "q", "View reservation queues", list_reservations_flow),
        MenuItem("3", "b", "Borrow a book for a user", borrow_on_behalf_flow),
        MenuItem("4", "r", "Return a book for a user", return_on_behalf_flow),
    ], back_label="Back")
    menu.run()


@admin_required
def list_loans_flow():
    print_table(query_service.get_active_loans(), LOAN_COLUMNS)


@admin_required
def list_reservations_flow():
    print_table(query_service.get_reservations(), RESERVATION_COLUMNS)


@admin_required
def borrow_on_behalf_flow():
    student_id = _prompt_student_id()
    if student_id is None:
        return
    book_id = _prompt_book_id()
    if book_id is None:
        return
    _show_result(borrow_service.borrow_book(student_id, book_id))


@admin_required
def return_on_behalf_flow():
    student_id = _prompt_student_id()
    if student_id is None:
        return
    book_id = _prompt_book_id()
    if book_id is None:
        return
    _show_result(borrow_service.return_book(student_id, book_id))


@admin_required
def show_statistics():
    stats = query_service.get_system_statistics()
    print_header("SYSTEM STATISTICS")
    print(f"Total books        : {stats['total_books']}")
    print(f"Total users        : {stats['total_users']}")
    print(f"Current loans      : {stats['active_loans']}")
    print(f"Current reservations: {stats['active_reservations']}")
    print(f"\nInsufficient stock (fewer than {LOW_STOCK_THRESHOLD} copies):")
    print_table(stats["low_stock_books"], [("BookName", "Title", 30), ("BookId", "Book ID", 16),
                                           ("NumStorage", "Stock", 6)])
    print("\nCirculation frequency (most circulated first):")
    print_table(stats["circulation_frequency"], [("BookId", "Book ID", 16),
                                                 ("BookName", "Title", 30),
                                                 ("Frequency", "Times", 6)])
    if confirm("Generate statistical charts (PNG) into data/charts?"):
        paths = chart_generator.generate_all_statistics_charts()
        if paths:
            for path in paths:
                print(f"Chart saved: {path}")
        else:
            print("No charts were generated (no data or matplotlib unavailable).")


def show_data_management():
    menu = Menu("DATA IMPORT/EXPORT AND BACKUP", [
        MenuItem("1", "u", "Export users to CSV", export_users_flow),
        MenuItem("2", "b", "Export books to JSON", export_books_flow),
        MenuItem("3", "i", "Import users/books from JSON or CSV", import_data_flow),
        MenuItem("4", "k", "Back up database now", backup_now_flow),
        MenuItem("5", "l", "List backups", list_backups_flow),
        MenuItem("6", "r", "Restore database from backup", restore_flow),
        MenuItem("7", "a", "Start periodic automatic backup", start_auto_backup_flow),
    ], back_label="Back")
    menu.run()


@admin_required
def export_users_flow():
    path = data_service.export_users_csv()
    print(f"Users exported to: {path}" if path else "Export failed. See the log for details.")


@admin_required
def export_books_flow():
    path = data_service.export_books_json()
    print(f"Books exported to: {path}" if path else "Export failed. See the log for details.")


@admin_required
def import_data_flow():
    path = ask("Path to a .json or .csv file (blank = cancel): ")
    if not path:
        return
    _show_result(data_service.import_data(path))


@admin_required
def backup_now_flow():
    path = data_service.backup_database()
    print(f"Backup saved to: {path}" if path else "Backup failed. See the log for details.")


@admin_required
def list_backups_flow():
    backups = data_service.list_backups()
    if not backups:
        print("No backups found.")
    for backup in backups:
        print(backup)


@admin_required
def restore_flow():
    backups = data_service.list_backups()
    if not backups:
        print("No backups available to restore.")
        return
    for index, backup in enumerate(backups, start=1):
        print(f"  [{index}] {backup}")
    choice = ask("Enter the backup number to restore (blank = cancel): ")
    if not choice.isdigit() or not 1 <= int(choice) <= len(backups):
        print("No restore performed.")
        return
    selected = backups[int(choice) - 1]
    if not confirm("Restoring replaces the current database. Continue?"):
        print("Restore cancelled.")
        return
    if data_service.restore_database(selected):
        print("Database restored successfully (a safety backup of the previous state was made).")
    else:
        print("Restore failed. The current database was not changed.")


@admin_required
def start_auto_backup_flow():
    if data_service.start_auto_backup(AUTO_BACKUP_INTERVAL_SECONDS):
        hours = AUTO_BACKUP_INTERVAL_SECONDS // 3600
        print(f"Automatic backups started (every {hours} hour(s)) into data/backup.")
    else:
        print("Automatic backup is already running.")
