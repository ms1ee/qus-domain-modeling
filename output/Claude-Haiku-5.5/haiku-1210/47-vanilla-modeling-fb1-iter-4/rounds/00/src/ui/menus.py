"""Menu structure and interactive workflows of the command-line application."""
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS, LOW_STOCK_THRESHOLD
from models.circulation import due_date, is_overdue
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.database import db_manager, init_database
from utils.logger import read_log_entries
from utils.validators import validator
from ui.console import (
    CancelOperation,
    MenuItem,
    confirm,
    print_header,
    print_table,
    prompt,
    prompt_field,
    prompt_secret,
    prompt_update,
    run_menu,
    show_result,
)

APP_VERSION = "1.0.0"
BOOK_HEADERS = ["Book ID", "Title", "Author", "Category", "Publisher", "Published", "Stock", "Available", "Reserved"]


def _current_user():
    return auth_service.current_user


def _user_label():
    user = _current_user()
    if user is None:
        return "-"
    return f"{user.name} ({user.student_id})"


def _book_row(book):
    return [
        book.book_id,
        book.book_name,
        book.author,
        book.category or "-",
        book.publisher or "-",
        book.publish_time or "-",
        book.num_storage,
        book.num_can_borrow,
        book.num_bookinged,
    ]


def _print_book_detail(book):
    print(f"  Book ID    : {book.book_id}")
    print(f"  Title      : {book.book_name}")
    print(f"  Author     : {book.author}")
    print(f"  Category   : {book.category or '-'}")
    print(f"  Publisher  : {book.publisher or '-'}")
    print(f"  Published  : {book.publish_time or '-'}")
    print(f"  Stock      : {book.num_storage}   Available: {book.num_can_borrow}   Reserved: {book.num_bookinged}")


# ---------------------------------------------------------------- main menu

def main_menu():
    items = [
        MenuItem("1", "l", "Log in", login_action),
        MenuItem("2", "r", "Register new account", register_action),
        MenuItem("3", "i", "System information", system_info_action),
        MenuItem("4", "h", "Help", help_action),
    ]
    run_menu(
        "LIBRARY MANAGEMENT SYSTEM - MAIN MENU",
        items,
        back_label="Exit system",
        back_shortcut="q",
        back_keys=("0", "q", "exit"),
    )


def login_action():
    print_header("User login")
    student_id = prompt_field("Student ID", validator.validate_student_id)
    password = prompt_secret("Password")
    ok, message = auth_service.login(student_id, password)
    show_result(ok, message)
    if not ok:
        return
    try:
        if auth_service.is_admin():
            admin_menu()
        else:
            user_menu(back_label="Logout")
    finally:
        auth_service.logout()


def _prompt_new_password():
    while True:
        password = prompt_secret("Password (6-32 characters)")
        ok, error = validator.validate_password(password)
        if not ok:
            print(f"  [!] {error}")
            continue
        repeat = prompt_secret("Confirm password")
        if repeat != password:
            print("  [!] The passwords do not match. Please try again.")
            continue
        return password


def register_action():
    print_header("New account registration")
    while True:
        student_id = prompt_field("Student ID (1-20 letters/digits)", validator.validate_student_id)
        if user_service.get_user_by_id(student_id) is None:
            break
        print(f"  [!] Student ID '{student_id}' is already registered. Please enter another one.")
    name = prompt_field("Name (1-20 characters)", validator.validate_name)
    password = _prompt_new_password()
    tel = prompt_field("Contact phone or email", validator.validate_contact, optional=True)
    ok, message = user_service.register_user(student_id, name, password, tel)
    show_result(ok, message)


def system_info_action():
    print_header("System information")
    print(f"  Application version : {APP_VERSION}")
    print(f"  Database mode       : {db_mode_manager.current_mode or 'unknown'}")
    print(f"  Database file       : {db_manager.db_path}")
    print(f"  Log file            : {FILE_PATHS['log_file']}")
    print(f"  Backup directory    : {FILE_PATHS['backup_dir']}")
    print(f"  Chart directory     : {FILE_PATHS['charts_dir']}")
    print()
    init_database()


def help_action():
    print_header("Help")
    print("INPUT FORMATS")
    print("  Student ID : 1-20 letters or digits, e.g. 2024001")
    print("  Name       : 1-20 characters (Chinese or English letters, spaces, . - ')")
    print("  Password   : 6-32 characters")
    print("  Contact    : optional phone number or email, up to 30 characters")
    print("  Book ID    : 1-30 characters, ISBN recommended, must be unique")
    print("  Title      : 1-30 characters;  Author: 1-20 characters")
    print("  Category   : optional, up to 10 characters;  Publisher: optional, up to 30 characters")
    print("  Date       : YYYY-MM-DD, e.g. 2024-05-31 (validated as a real calendar date)")
    print("  Quantity   : non-negative whole number")
    print()
    print("FUNCTIONS")
    print("  Regular users : borrow (max 5 books), return, reserve out-of-stock books,")
    print("                  query books, view personal circulation history (loan period 30 days)")
    print("  Administrators: user management, book management (add/update/delete/search),")
    print("                  circulation management, statistics and charts, system logs,")
    print("                  data import/export (JSON/CSV), backup and restore")
    print()
    print("SHORTCUT KEYS")
    print("  Each menu shows a number and a shortcut key; either can be typed.")
    print("  0 or b returns to the previous menu. Type /cancel to abort a form.")
    print()
    print("DEFAULT ADMINISTRATOR ACCOUNT")
    print("  Student ID: admin   (change the password after the first login)")


# ---------------------------------------------------------------- regular user

def user_menu(back_label="Logout"):
    items = [
        MenuItem("1", "bo", "Borrow a book", borrow_action),
        MenuItem("2", "rt", "Return a book", return_action),
        MenuItem("3", "rs", "Reserve an out-of-stock book", reserve_action),
        MenuItem("4", "qy", "Query books and my records", query_menu, submenu=True),
    ]
    run_menu(f"REGULAR USER MENU - {_user_label()}", items, back_label=back_label, back_shortcut="b")


def query_menu():
    items = [
        MenuItem("1", "sb", "Search books (multi-condition)", search_books_action),
        MenuItem("2", "bs", "Book status and circulation", book_status_action),
        MenuItem("3", "mh", "My circulation history", history_action),
    ]
    run_menu("QUERY MENU", items)


def _prompt_book_id():
    return prompt_field("Book ID", validator.validate_book_id)


def borrow_action():
    print_header("Borrow a book")
    book_id = _prompt_book_id()
    ok, message = borrow_service.borrow_book(_current_user().student_id, book_id)
    show_result(ok, message)


def return_action():
    print_header("Return a book")
    book_id = _prompt_book_id()
    ok, message = borrow_service.return_book(_current_user().student_id, book_id)
    show_result(ok, message)


def reserve_action():
    print_header("Reserve a book")
    book_id = _prompt_book_id()
    ok, message = borrow_service.reserve_book(_current_user().student_id, book_id)
    show_result(ok, message)


def search_books_action():
    print_header("Search books")
    print("Leave a condition empty to skip it. Conditions are combined with AND.")
    title = prompt("Title keyword (fuzzy match): ") or None
    author = prompt("Author (exact match): ") or None
    category = prompt("Category (exact match): ") or None
    book_id = prompt("Book ID (exact match): ") or None
    publisher = prompt("Publisher (exact match): ") or None
    if not any((title, author, category, book_id, publisher)):
        show_result(False, "At least one search condition is required.")
        return
    books = book_service.search_books(
        title=title, author=author, category=category, book_id=book_id, publisher=publisher
    )
    print(f"  {len(books)} book(s) found.")
    print_table(BOOK_HEADERS, [_book_row(book) for book in books])


def book_status_action():
    print_header("Book status")
    book_id = _prompt_book_id()
    status = book_service.get_book_status(book_id)
    if status is None:
        show_result(False, f"No book found with ID '{book_id}'.")
        return
    _print_book_detail(status["book"])
    print()
    print("Currently borrowed by:")
    rows = []
    for loan in status["borrowers"]:
        state = "OVERDUE" if is_overdue(loan["BorrowTime"]) else "Borrowed"
        rows.append([loan["StudentId"], loan["UserName"] or "-", loan["BorrowTime"],
                     due_date(loan["BorrowTime"]), state])
    print_table(["Student ID", "Name", "Borrowed on", "Due date", "Status"], rows)
    print()
    print("Reservation queue:")
    print_table(
        ["Queue no.", "Student ID", "Name"],
        [[item["BookingState"], item["StudentId"], item["UserName"] or "-"] for item in status["reservations"]],
    )
    print(f"\n  Completed returns: {status['returned_count']}")


def history_action():
    print_header("My circulation history")
    records = borrow_service.get_user_records(_current_user().student_id)
    print("Currently borrowed:")
    rows = []
    for record in records["borrowed"]:
        state = "OVERDUE" if is_overdue(record.borrow_time) else "Borrowed"
        rows.append([record.book_id, record.book_name or "-", record.borrow_time,
                     due_date(record.borrow_time), state])
    print_table(["Book ID", "Title", "Borrowed on", "Due date", "Status"], rows)
    print()
    print("Reservations:")
    print_table(
        ["Book ID", "Title", "Queue no."],
        [[record.book_id, record.book_name or "-", record.booking_state] for record in records["reserved"]],
    )
    print()
    print("Past returns:")
    print_table(
        ["Book ID", "Title", "Borrowed on", "Returned on"],
        [[record.book_id, record.book_name or "-", record.borrow_time, record.return_time]
         for record in records["returned"]],
    )


# ---------------------------------------------------------------- administrator

def admin_menu():
    items = [
        MenuItem("1", "um", "User management", user_management_menu, submenu=True),
        MenuItem("2", "bm", "Book management", book_management_menu, submenu=True),
        MenuItem("3", "cm", "Circulation management", circulation_menu, submenu=True),
        MenuItem("4", "st", "System statistics and logs", statistics_menu, submenu=True),
        MenuItem("5", "dt", "Data import/export and backup", data_menu, submenu=True),
        MenuItem("6", "uf", "Regular user functions", lambda: user_menu(back_label="Back"), submenu=True),
    ]
    run_menu(f"ADMINISTRATOR MENU - {_user_label()}", items, back_label="Logout", back_shortcut="b")


# user management

def user_management_menu():
    items = [
        MenuItem("1", "ls", "List all users", list_users_action),
        MenuItem("2", "nu", "Register new user", register_action),
        MenuItem("3", "up", "Update user information", update_user_action),
        MenuItem("4", "ro", "Change user role/permission", change_role_action),
        MenuItem("5", "du", "Delete user account", delete_user_action),
    ]
    run_menu("USER MANAGEMENT", items)


def list_users_action():
    users = user_service.get_all_users()
    print(f"  {len(users)} user(s) registered.")
    print_table(
        ["Student ID", "Name", "Role", "Contact", "Created"],
        [[u.student_id, u.name, u.role_name, u.tel or "-", u.create_time or "-"] for u in users],
    )


def _show_user(user):
    print(f"  Student ID : {user.student_id}")
    print(f"  Name       : {user.name}")
    print(f"  Role       : {user.role_name}")
    print(f"  Contact    : {user.tel or '-'}")


def update_user_action():
    print_header("Update user information")
    student_id = prompt_field("Student ID of the user", validator.validate_student_id)
    target = user_service.get_user_by_id(student_id)
    if target is None:
        show_result(False, f"User '{student_id}' does not exist.")
        return
    _show_user(target)
    print("  Press Enter to keep the current value.")
    name = prompt_update("New name", validator.validate_name)
    password = None
    new_password = prompt_secret("New password (Enter to keep)")
    if new_password != "":
        ok, error = validator.validate_password(new_password)
        if not ok:
            show_result(False, error)
            return
        password = new_password
    tel = prompt_update("New contact", validator.validate_contact)
    ok, message = user_service.update_user(student_id, name=name, password=password, tel=tel)
    show_result(ok, message)


def change_role_action():
    print_header("Change user role")
    student_id = prompt_field("Student ID of the user", validator.validate_student_id)
    if _current_user() is not None and student_id == _current_user().student_id:
        show_result(False, "You cannot change your own role.")
        return
    target = user_service.get_user_by_id(student_id)
    if target is None:
        show_result(False, f"User '{student_id}' does not exist.")
        return
    _show_user(target)
    new_role = prompt_field(
        "New role (1 = administrator, 0 = regular user)",
        lambda value: (value in ("0", "1"), "Enter 0 or 1."),
    )
    if not confirm(f"Change the role of '{student_id}' to {'administrator' if new_role == '1' else 'regular user'}?"):
        print("  Operation cancelled.")
        return
    ok, message = user_service.set_user_role(student_id, new_role == "1")
    show_result(ok, message)


def delete_user_action():
    print_header("Delete user account")
    student_id = prompt_field("Student ID of the user", validator.validate_student_id)
    if _current_user() is not None and student_id == _current_user().student_id:
        show_result(False, "You cannot delete the account you are logged in with.")
        return
    target = user_service.get_user_by_id(student_id)
    if target is None:
        show_result(False, f"User '{student_id}' does not exist.")
        return
    _show_user(target)
    if not confirm(f"Permanently delete user '{student_id}'? This cannot be undone."):
        print("  Operation cancelled.")
        return
    ok, message = user_service.delete_user(student_id)
    show_result(ok, message)


# book management

def book_management_menu():
    items = [
        MenuItem("1", "ab", "Add a book", add_book_action),
        MenuItem("2", "ub", "Update book information", update_book_action),
        MenuItem("3", "db", "Delete a book", delete_book_action),
        MenuItem("4", "sb", "Search books", search_books_action),
        MenuItem("5", "bs", "Book status", book_status_action),
        MenuItem("6", "lb", "List all books", list_books_action),
    ]
    run_menu("BOOK MANAGEMENT", items)


def _prompt_new_book_id():
    while True:
        book_id = prompt_field("Book ID (ISBN recommended, 1-30 chars)", validator.validate_book_id)
        if book_service.get_book_by_id(book_id) is None:
            return book_id
        print(f"  [!] Book ID '{book_id}' already exists. Please use a unique ID.")


def add_book_action():
    print_header("Add a new book")
    title = prompt_field("Book title (1-30 characters)", validator.validate_book_name)
    book_id = _prompt_new_book_id()
    author = prompt_field("Author (1-20 characters)", validator.validate_author)
    category = prompt_field("Category (up to 10 characters)", validator.validate_category, optional=True)
    publisher = prompt_field("Publisher (up to 30 characters)", validator.validate_publisher, optional=True)
    publish_time = prompt_field("Publication date (YYYY-MM-DD)", validator.validate_date, optional=True)
    stock = prompt_field("Stock quantity (non-negative integer)", validator.validate_quantity)
    ok, message = book_service.add_book(
        title, book_id, author, category, publisher, publish_time, int(stock)
    )
    show_result(ok, message)


def update_book_action():
    print_header("Update book information")
    book_id = prompt_field("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        show_result(False, f"No book found with ID '{book_id}'.")
        return
    _print_book_detail(book)
    print("  Press Enter to keep the current value.")
    changes = {}
    title = prompt_update("New title", validator.validate_book_name)
    if title is not None:
        changes["book_name"] = title
    author = prompt_update("New author", validator.validate_author)
    if author is not None:
        changes["author"] = author
    category = prompt_update("New category", validator.validate_category)
    if category is not None:
        changes["category"] = category
    publisher = prompt_update("New publisher", validator.validate_publisher)
    if publisher is not None:
        changes["publisher"] = publisher
    publish_time = prompt_update("New publication date (YYYY-MM-DD)", validator.validate_date)
    if publish_time is not None:
        changes["publish_time"] = publish_time
    stock = prompt_update("New stock quantity", validator.validate_quantity)
    if stock is not None:
        changes["num_storage"] = int(stock)
    if not changes:
        show_result(False, "No changes were entered.")
        return
    ok, message = book_service.update_book(book_id, **changes)
    show_result(ok, message)


def delete_book_action():
    print_header("Delete a book")
    book_id = prompt_field("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        show_result(False, f"No book found with ID '{book_id}'.")
        return
    _print_book_detail(book)
    if not confirm(f"Permanently delete '{book.book_name}' ({book_id})?"):
        print("  Operation cancelled.")
        return
    ok, message = book_service.delete_book(book_id)
    show_result(ok, message)


def list_books_action():
    books = book_service.get_all_books()
    print(f"  {len(books)} book(s) in the library.")
    print_table(BOOK_HEADERS, [_book_row(book) for book in books])


# circulation management

def circulation_menu():
    items = [
        MenuItem("1", "al", "Active loans and overdue items", active_loans_action),
        MenuItem("2", "rq", "Reservation queues", reservation_queue_action),
    ]
    run_menu("CIRCULATION MANAGEMENT", items)


def active_loans_action():
    loans = borrow_service.get_all_active_loans()
    print(f"  {len(loans)} active loan(s).")
    rows = []
    for loan in loans:
        state = "OVERDUE" if is_overdue(loan["BorrowTime"]) else "Borrowed"
        rows.append([loan["StudentId"], loan["UserName"] or "-", loan["BookId"],
                     loan["BookName"] or "-", loan["BorrowTime"], due_date(loan["BorrowTime"]), state])
    print_table(["Student ID", "Name", "Book ID", "Title", "Borrowed on", "Due date", "Status"], rows)


def reservation_queue_action():
    entries = borrow_service.get_all_reservations()
    print(f"  {len(entries)} reservation(s) in queue.")
    print_table(
        ["Book ID", "Title", "Queue no.", "Student ID", "Name"],
        [[e["BookId"], e["BookName"] or "-", e["BookingState"], e["StudentId"], e["UserName"] or "-"]
         for e in entries],
    )


# statistics

def statistics_menu():
    items = [
        MenuItem("1", "ss", "System summary", summary_action),
        MenuItem("2", "ls", "Low-stock books", low_stock_action),
        MenuItem("3", "cf", "Circulation frequency", frequency_action),
        MenuItem("4", "gc", "Generate statistical charts", charts_action),
        MenuItem("5", "lg", "Recent system logs", logs_action),
    ]
    run_menu("SYSTEM STATISTICS", items)


def summary_action():
    summary = stats_service.get_summary()
    if summary is None:
        show_result(False, "Statistics are unavailable because of a database error.")
        return
    rows = [
        ["Total books", summary["total_books"]],
        ["Total users", summary["total_users"]],
        ["Total copies (stock)", summary["total_copies"]],
        ["Available copies", summary["available_copies"]],
        ["Current loans", summary["active_loans"]],
        ["Current reservations", summary["active_reservations"]],
        [f"Low-stock books (< {LOW_STOCK_THRESHOLD})", summary["low_stock_books"]],
    ]
    print_table(["Metric", "Value"], rows)


def low_stock_action():
    books = book_service.get_low_stock_books(LOW_STOCK_THRESHOLD)
    print(f"  Books with stock below {LOW_STOCK_THRESHOLD}: {len(books)}")
    print_table(
        ["Title", "Book ID", "Current stock"],
        [[b["book_name"], b["book_id"], b["num_storage"]] for b in books],
    )


def frequency_action():
    items = book_service.get_circulation_frequency()
    print_table(
        ["Book ID", "Title", "Circulation count"],
        [[item["book_id"], item["book_name"], item["times"]] for item in items],
    )


def charts_action():
    frequency = book_service.get_circulation_frequency()
    top_books = [(item["book_name"], item["times"]) for item in frequency if item["times"] > 0][:10]
    available, on_loan = stats_service.get_inventory_distribution()
    bar_path = chart_generator.circulation_bar_chart(top_books)
    pie_path = chart_generator.status_pie_chart([("Available", available), ("On loan", on_loan)])
    removed = chart_generator.cleanup_old_charts()
    for label, path in (("Circulation bar chart", bar_path), ("Copy status pie chart", pie_path)):
        if path:
            show_result(True, f"{label} saved to {path}")
        else:
            show_result(False, f"{label}: no data to plot, or the chart could not be saved.")
    if removed:
        print(f"  Removed {removed} outdated chart file(s).")


def logs_action():
    entries = read_log_entries(limit=30)
    print_table(
        ["Time", "Type", "Content"],
        [[entry.operation_time, entry.operation_type, entry.operation_content] for entry in entries],
    )


# data management

def data_menu():
    items = [
        MenuItem("1", "eu", "Export user data (CSV)", export_users_action),
        MenuItem("2", "eb", "Export book data (JSON)", export_books_action),
        MenuItem("3", "iu", "Import users (JSON or CSV)", import_users_action),
        MenuItem("4", "ib", "Import books (JSON or CSV)", import_books_action),
        MenuItem("5", "bk", "Back up database", backup_action),
        MenuItem("6", "rs", "Restore database from backup", restore_action),
    ]
    run_menu("DATA IMPORT / EXPORT AND BACKUP", items)


def _ask_output_path(label):
    value = prompt(f"{label} (Enter for default location in data/export): ")
    return value or None


def export_users_action():
    ok, message = data_io_service.export_users_csv(_ask_output_path("Output CSV file"))
    show_result(ok, message)


def export_books_action():
    ok, message = data_io_service.export_books_json(_ask_output_path("Output JSON file"))
    show_result(ok, message)


def import_users_action():
    path = prompt_field("Input file path (.json or .csv)")
    ok, message = data_io_service.import_users(path)
    show_result(ok, message)


def import_books_action():
    path = prompt_field("Input file path (.json or .csv)")
    ok, message = data_io_service.import_books(path)
    show_result(ok, message)


def backup_action():
    ok, message = backup_service.backup_database()
    show_result(ok, f"Backup created: {message}" if ok else message)


def restore_action():
    backups = backup_service.list_backups()
    print("  Available backups:")
    if backups:
        for backup in backups:
            print(f"    - {backup}")
    else:
        print("    (none found in data/backup)")
    path = prompt_field("Backup file path to restore")
    if not confirm("Restore the database from this file? Current data will be replaced "
                   "(a safety backup is created first)."):
        raise CancelOperation()
    ok, message = backup_service.restore_database(path)
    show_result(ok, message)
