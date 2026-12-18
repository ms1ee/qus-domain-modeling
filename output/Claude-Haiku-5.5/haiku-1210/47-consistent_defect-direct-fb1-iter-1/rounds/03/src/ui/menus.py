"""Command-line menus for visitors, regular users and administrators."""
import functools
import os

from config.database_mode import db_mode_manager
from config.settings import (
    BACKUP_INTERVAL_SECONDS,
    FILE_PATHS,
    LOAN_PERIOD_DAYS,
    LOW_STOCK_THRESHOLD,
    MAX_BORROW_ADMIN,
    MAX_BORROW_REGULAR,
    MAX_COPIES_PER_USER_PER_BOOK,
)
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui.console import (
    ExitApp,
    Menu,
    ask,
    ask_password,
    confirm,
    print_header,
    print_result,
    print_table,
    show_shortcut_help,
)
from utils.database import db_manager
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"),
    ("Category", "Category"), ("Publisher", "Publisher"), ("PublishTime", "Published"),
    ("NumStorage", "Stock"), ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved"),
]
USER_COLUMNS = [
    ("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
    ("tel", "Contact"), ("CreateTime", "Registered"),
]
LOAN_COLUMNS = [
    ("StudentId", "Student ID"), ("BookId", "Book ID"), ("BookName", "Title"),
    ("BorrowTime", "Borrowed"), ("DueDate", "Due"), ("Overdue", "Overdue"),
]
CURRENT_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
    ("DueDate", "Due"), ("Overdue", "Overdue"),
]
RESERVATION_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("BookingState", "Queue #"),
    ("BorrowTime", "Reserved on"),
]
HISTORY_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
    ("ReturnTime", "Returned"),
]


# ----- helpers --------------------------------------------------------------
def _admin_only(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_admin():
            print_result(False, "Permission denied: administrator access required.")
            return None
        return func(*args, **kwargs)
    return wrapper


def _resolve_student(label="Student ID"):
    """Regular users act on their own account; others enter a student ID."""
    user = auth_service.current_user
    if user is not None and not user["IsAdmin"]:
        print(f"  Using your student ID: {user['StudentId']}")
        return user["StudentId"]
    return ask(label, validator.validate_student_id)


def _choice(*options):
    def check(value):
        return (value in options, f"Enter one of: {', '.join(options)}.")
    return check


def _ask_path(label):
    return ask(label).strip('"').strip("'")


def _report_export(path):
    if path:
        print_result(True, f"Exported to {path}")
    else:
        print_result(False, "Export failed. See logs/system.log for details.")


# ----- visitor / shared actions ---------------------------------------------
def _login_flow():
    print_header("Login")
    sid = ask("Student ID", validator.validate_student_id)
    password = ask_password("Password")
    ok, message = auth_service.login(sid, password)
    print_result(ok, message)
    if not ok:
        return
    try:
        if auth_service.is_admin():
            admin_menu.run()
        else:
            user_menu.run()
    finally:
        auth_service.logout()


def _register_flow():
    print_header("New User Registration")
    sid = ask("Student ID (letters/digits, 1-20 characters)", validator.validate_student_id)
    name = ask("Name (1-20 characters)", validator.validate_name)
    password = ask_password("Password (6-40 characters)")
    if password != ask_password("Confirm password"):
        print_result(False, "Passwords do not match.")
        return
    tel = ask("Contact phone or email (optional)", validator.validate_tel, optional=True)
    print_result(*user_service.register_user(sid, name, password, tel or None))


def action_borrow():
    print_header("Borrow a Book")
    sid = _resolve_student()
    bid = ask("Book ID", validator.validate_book_id)
    print_result(*borrow_service.borrow_book(sid, bid))


def action_return():
    print_header("Return a Book")
    sid = _resolve_student()
    bid = ask("Book ID", validator.validate_book_id)
    print_result(*borrow_service.return_book(sid, bid))


def action_reserve():
    print_header("Reserve a Book")
    sid = _resolve_student()
    bid = ask("Book ID", validator.validate_book_id)
    print_result(*borrow_service.reserve_book(sid, bid))


def action_cancel_reservation():
    print_header("Cancel a Reservation")
    sid = _resolve_student()
    bid = ask("Book ID", validator.validate_book_id)
    print_result(*borrow_service.cancel_reservation(sid, bid))


def action_search_books():
    print_header("Search Books (leave a field empty to skip it)")
    title = ask("Title keyword (fuzzy match)", optional=True)
    author = ask("Author (exact match)", optional=True)
    category = ask("Category (exact match)", optional=True)
    book_id = ask("Book ID (exact match)", optional=True)
    publisher = ask("Publisher (exact match)", optional=True)
    results = book_service.search_books(
        title=title or None,
        author=author or None,
        category=category or None,
        book_id=book_id or None,
        publisher=publisher or None,
    )
    print(f"  {len(results)} book(s) found.")
    print_table(results, BOOK_COLUMNS)


def action_book_status():
    print_header("Book Status")
    bid = ask("Book ID", validator.validate_book_id)
    status = book_service.get_book_status(bid)
    if status is None:
        print_result(False, "Book not found.")
        return
    book = status["book"]
    on_loan = book["NumStorage"] - book["NumCanBorrow"]
    print(f"  Title      : {book['BookName']}")
    print(f"  Book ID    : {book['BookId']}")
    print(f"  Author     : {book['Auth']}")
    print(f"  Category   : {book['Category'] or '-'}")
    print(f"  Publisher  : {book['Publisher'] or '-'}")
    print(f"  Published  : {book['PublishTime'] or '-'}")
    print(f"  Stock      : {book['NumStorage']} total, {book['NumCanBorrow']} available, "
          f"{on_loan} on loan, {book['NumBookinged']} reserved")
    print("  Current borrowers:")
    print_table(status["loans"], [("StudentId", "Student ID"), ("BorrowTime", "Borrowed on")])
    print("  Reservation queue:")
    print_table(status["reservations"], [
        ("QueuePosition", "Queue #"), ("StudentId", "Student ID"), ("ReservedOn", "Reserved on"),
    ])


def action_my_records():
    print_header("Circulation Records")
    sid = _resolve_student()
    if user_service.get_user_by_id(sid) is None:
        print_result(False, "Student ID not found.")
        return
    record = borrow_service.get_user_circulation(sid)
    print(f"  Currently borrowed ({len(record['current'])}):")
    print_table(record["current"], CURRENT_COLUMNS)
    print("  Reservations:")
    print_table(record["reservations"], RESERVATION_COLUMNS)
    print("  History (returned):")
    print_table(record["history"], HISTORY_COLUMNS)


def show_system_info():
    print_header("System Information")
    print(f"  Database mode     : {db_mode_manager.mode}")
    print(f"  Database file     : {db_manager.db_path}")
    print(f"  Connection status : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"  Log directory     : {FILE_PATHS['log_dir']}")
    print(f"  Chart directory   : {FILE_PATHS['chart_dir']}")
    print(f"  Backup directory  : {FILE_PATHS['backup_dir']}")
    print(f"  Loan period       : {LOAN_PERIOD_DAYS} days")
    print(f"  Borrow limits     : regular {MAX_BORROW_REGULAR}, administrator {MAX_BORROW_ADMIN}")
    print(f"  Copies per user   : up to {MAX_COPIES_PER_USER_PER_BOOK} copies of one book")
    print(f"  Automatic backup  : every {BACKUP_INTERVAL_SECONDS // 3600} hours")


def show_input_help():
    print_header("Input Format Instructions")
    print("  Student ID : 1-20 characters, letters and digits only")
    print("  Name       : 1-20 characters, Chinese characters or English letters")
    print("  Password   : 6-40 characters (stored as an MD5 hash)")
    print("  Contact    : optional phone number (e.g. +86 13800000000) or email")
    print("  Book ID    : 1-30 characters, letters, digits, '-', '_' or '.' (ISBN recommended)")
    print("  Title      : 1-30 characters; Author: 1-20; Category: up to 10; Publisher: up to 30")
    print("  Dates      : YYYY-MM-DD (e.g. 2024-03-15), must be a real calendar date")
    print("  Stock      : whole number, zero or greater")
    print("  Cancel     : type /back at any prompt")


def show_function_help():
    print_header("Function Descriptions")
    print("  Login           : sign in as a regular user or administrator")
    print("  Register        : create a regular user account")
    print(f"  Borrow          : borrow a copy (max {MAX_COPIES_PER_USER_PER_BOOK} per book; "
          f"{MAX_BORROW_REGULAR} books for regular users, {MAX_BORROW_ADMIN} for administrators)")
    print(f"  Return          : return a copy; loan period is {LOAN_PERIOD_DAYS} days")
    print("  Reserve         : join the queue for an out-of-stock book")
    print("  Search          : find books by title, author, category, ID or publisher")
    print("  Book status     : see stock, borrowers and the reservation queue of a book")
    print("  My records      : see current loans, reservations and history")
    print("  User management : (admin) list, register, update, delete users and change roles")
    print("  Book management : (admin) add, update, delete books, change stock, import/export")
    print("  Circulation     : (admin) active and overdue loans, act for any student")
    print("  Statistics      : (admin) summary, low stock, circulation ranking, PNG charts")
    print("  Data management : (admin) backup, restore, import and export JSON/CSV")


# ----- administrator: user management ---------------------------------------
@_admin_only
def action_list_users():
    users = user_service.get_all_users()
    rows = [dict(user, Role="Administrator" if user["IsAdmin"] else "Regular user") for user in users]
    print_table(rows, USER_COLUMNS)


@_admin_only
def action_register_user():
    _register_flow()


@_admin_only
def action_update_user():
    sid = ask("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_result(False, "User not found.")
        return
    print(f"  Current: name={user['Name']}, contact={user['tel'] or '-'}, "
          f"role={'Administrator' if user['IsAdmin'] else 'Regular user'}")
    print("  Press Enter to keep the current value.")
    name = ask("New name", validator.validate_name, optional=True)
    tel = ask("New contact", validator.validate_tel, optional=True)
    password = ask_password("New password (6-40 characters)") if confirm("Change the password?") else None
    print_result(*user_service.update_user(sid, name=name or None, password=password, tel=tel or None))


@_admin_only
def action_delete_user():
    sid = ask("Student ID to delete", validator.validate_student_id)
    if sid == auth_service.actor_id():
        print_result(False, "You cannot delete the account you are logged in with.")
        return
    if user_service.get_user_by_id(sid) is None:
        print_result(False, "User not found.")
        return
    if not confirm(f"Permanently delete user '{sid}' and all their circulation records?"):
        print("  Deletion cancelled.")
        return
    print_result(*user_service.delete_user(sid))


@_admin_only
def action_change_role():
    sid = ask("Student ID", validator.validate_student_id)
    if user_service.get_user_by_id(sid) is None:
        print_result(False, "User not found.")
        return
    role = ask("New role (1 = administrator, 0 = regular user)", _choice("0", "1"))
    if sid == auth_service.actor_id() and role == "0":
        print_result(False, "You cannot remove your own administrator privileges.")
        return
    print_result(*user_service.set_user_role(sid, role == "1"))


user_mgmt_menu = Menu("User Management", [
    ("l", "List all users", action_list_users),
    ("a", "Register a new user", action_register_user),
    ("u", "Update user information", action_update_user),
    ("d", "Delete user", action_delete_user),
    ("r", "Change user role (privilege level)", action_change_role),
])


# ----- administrator: book management ---------------------------------------
@_admin_only
def action_add_book():
    print_header("Add a Book")
    title = ask("Book title (1-30 characters)", validator.validate_book_name)
    book_id = ask("Book ID (1-30 characters, ISBN recommended)", validator.validate_book_id)
    author = ask("Author (1-20 characters)", validator.validate_author)
    category = ask("Category (optional, up to 10 characters)", validator.validate_category, optional=True)
    publisher = ask("Publisher (optional, up to 30 characters)", validator.validate_publisher, optional=True)
    publish_time = ask("Publication date YYYY-MM-DD (optional)", validator.validate_date, optional=True)
    stock = ask("Stock quantity (whole number)", validator.validate_non_negative_int)
    print_result(*book_service.add_book(
        title, book_id, author, category or None, publisher or None, publish_time or None, int(stock)
    ))


@_admin_only
def action_update_book():
    bid = ask("Book ID", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print_result(False, "Book not found.")
        return
    print("  Press Enter to keep the current value.")
    title = ask(f"Title [{book['BookName']}]", validator.validate_book_name, optional=True)
    author = ask(f"Author [{book['Auth']}]", validator.validate_author, optional=True)
    category = ask(f"Category [{book['Category'] or '-'}]", validator.validate_category, optional=True)
    publisher = ask(f"Publisher [{book['Publisher'] or '-'}]", validator.validate_publisher, optional=True)
    publish_time = ask(f"Publication date [{book['PublishTime'] or '-'}]", validator.validate_date, optional=True)
    print_result(*book_service.update_book(
        bid,
        book_name=title or None,
        auth=author or None,
        category=category or None,
        publisher=publisher or None,
        publish_time=publish_time or None,
    ))


@_admin_only
def action_update_stock():
    bid = ask("Book ID", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print_result(False, "Book not found.")
        return
    print(f"  Current stock: {book['NumStorage']} total, {book['NumCanBorrow']} available")
    new_stock = ask("New total stock", validator.validate_non_negative_int)
    print_result(*book_service.update_stock(bid, int(new_stock)))


@_admin_only
def action_delete_book():
    bid = ask("Book ID to delete", validator.validate_book_id)
    if book_service.get_book_by_id(bid) is None:
        print_result(False, "Book not found.")
        return
    if not confirm(f"Permanently delete book '{bid}'? Only books without circulation records can be deleted"):
        print("  Deletion cancelled.")
        return
    print_result(*book_service.delete_book(bid))


@_admin_only
def action_list_books():
    print_table(book_service.get_all_books(), BOOK_COLUMNS)


@_admin_only
def action_import_books():
    path = _ask_path("Path to a .json or .csv file of books")
    print_result(*data_io_service.import_books(path))


@_admin_only
def action_export_books():
    fmt = ask("Format: 1 = JSON, 2 = CSV", _choice("1", "2"))
    path = data_io_service.export_books_json() if fmt == "1" else data_io_service.export_books_csv()
    _report_export(path)


book_mgmt_menu = Menu("Book Management", [
    ("a", "Add a book", action_add_book),
    ("u", "Update book information", action_update_book),
    ("k", "Update stock quantity", action_update_stock),
    ("d", "Delete a book", action_delete_book),
    ("s", "Search books", action_search_books),
    ("t", "Book status", action_book_status),
    ("l", "List all books", action_list_books),
    ("i", "Import books (JSON/CSV)", action_import_books),
    ("e", "Export books (JSON/CSV)", action_export_books),
])


# ----- administrator: circulation management --------------------------------
@_admin_only
def action_active_loans():
    print_table(borrow_service.get_active_loans(), LOAN_COLUMNS)


@_admin_only
def action_overdue_loans():
    loans = borrow_service.get_overdue_loans()
    print(f"  {len(loans)} overdue loan(s).")
    print_table(loans, LOAN_COLUMNS)


circulation_menu = Menu("Circulation Management", [
    ("l", "Active loans", action_active_loans),
    ("o", "Overdue loans", action_overdue_loans),
    ("b", "Borrow a book for a student", action_borrow),
    ("r", "Return a book for a student", action_return),
    ("v", "Reserve a book for a student", action_reserve),
    ("c", "Cancel a reservation for a student", action_cancel_reservation),
])


# ----- administrator: statistics --------------------------------------------
@_admin_only
def action_summary():
    summary = stats_service.get_summary()
    print_header("System Statistics")
    labels = [
        ("total_books", "Total books"),
        ("total_copies", "Total copies"),
        ("available_copies", "Available copies"),
        ("total_users", "Total users"),
        ("current_loans", "Current loans"),
        ("current_reservations", "Current reservations"),
    ]
    for key, label in labels:
        print(f"  {label:<22}: {summary.get(key, 0)}")


@_admin_only
def action_low_stock():
    print_header(f"Books with stock below {LOW_STOCK_THRESHOLD}")
    print_table(stats_service.get_low_stock_books(), [
        ("BookName", "Title"), ("BookId", "Book ID"), ("NumStorage", "Current stock"),
    ])


@_admin_only
def action_circulation_frequency():
    print_header("Circulation Frequency (most borrowed first)")
    print_table(stats_service.get_circulation_frequency(), [
        ("BookId", "Book ID"), ("BookName", "Title"), ("Times", "Circulations"),
    ])


@_admin_only
def action_charts():
    paths = stats_service.generate_charts()
    if not paths:
        print_result(False, "No chart data available or chart generation failed.")
        return
    for path in paths:
        print_result(True, f"Chart saved: {path}")


statistics_menu = Menu("System Statistics", [
    ("s", "Summary", action_summary),
    ("w", "Low-stock books", action_low_stock),
    ("f", "Circulation frequency", action_circulation_frequency),
    ("g", "Generate PNG charts", action_charts),
])


# ----- administrator: data management ---------------------------------------
@_admin_only
def action_backup():
    path = backup_service.create_backup()
    if path:
        print_result(True, f"Backup created: {path}")
    else:
        print_result(False, "Backup failed. See logs/system.log for details.")


@_admin_only
def action_restore():
    backups = backup_service.list_backups()
    if backups:
        for index, path in enumerate(backups, start=1):
            print(f"  {index}. {os.path.basename(path)}")
    else:
        print("  No backups found in data/backup.")
    choice = ask("Backup number or full file path")
    if choice.isdigit() and 1 <= int(choice) <= len(backups):
        path = backups[int(choice) - 1]
    else:
        path = choice.strip('"').strip("'")
    if not confirm("Restore will overwrite the current database (a snapshot is taken first). Continue?"):
        print("  Restore cancelled.")
        return
    print_result(*backup_service.restore_backup(path))


@_admin_only
def action_export_users():
    fmt = ask("Format: 1 = CSV, 2 = JSON", _choice("1", "2"))
    path = data_io_service.export_users_csv() if fmt == "1" else data_io_service.export_users_json()
    _report_export(path)


@_admin_only
def action_import_data():
    kind = ask("Data type: 1 = books, 2 = users", _choice("1", "2"))
    path = _ask_path("Path to a .json or .csv file")
    if kind == "1":
        print_result(*data_io_service.import_books(path))
    else:
        print_result(*data_io_service.import_users(path))


data_mgmt_menu = Menu("Data Management", [
    ("b", "Create database backup", action_backup),
    ("r", "Restore from backup", action_restore),
    ("u", "Export users (CSV/JSON)", action_export_users),
    ("e", "Export books (CSV/JSON)", action_export_books),
    ("i", "Import data (JSON/CSV)", action_import_data),
])


# ----- menus -----------------------------------------------------------------
user_menu = Menu("User Menu - Borrowing, Returns and Queries", [
    ("b", "Borrow a book", action_borrow),
    ("r", "Return a book", action_return),
    ("v", "Reserve a book", action_reserve),
    ("c", "Cancel a reservation", action_cancel_reservation),
    ("s", "Search books", action_search_books),
    ("t", "Book status", action_book_status),
    ("m", "My circulation records", action_my_records),
])

admin_menu = Menu("Administrator Menu", [
    ("u", "User management", user_mgmt_menu.run),
    ("k", "Book management", book_mgmt_menu.run),
    ("c", "Circulation management", circulation_menu.run),
    ("t", "System statistics", statistics_menu.run),
    ("d", "Data management (backup, import/export)", data_mgmt_menu.run),
    ("f", "Regular user functions", user_menu.run),
])


def _exit_app():
    raise ExitApp()


def _show_shortcuts():
    show_shortcut_help()


help_menu = Menu("Help", [
    ("i", "Input format instructions", show_input_help),
    ("f", "Function descriptions", show_function_help),
    ("k", "Shortcut keys", _show_shortcuts),
])

main_menu = Menu("Library Management System - Main Menu", [
    ("l", "Login", _login_flow),
    ("r", "Register a new account", _register_flow),
    ("b", "Borrow a book (no login required)", action_borrow),
    ("s", "Search books (no login required)", action_search_books),
    ("i", "System information", show_system_info),
    ("h", "Help", help_menu.run),
    ("x", "Exit system", _exit_app),
])
