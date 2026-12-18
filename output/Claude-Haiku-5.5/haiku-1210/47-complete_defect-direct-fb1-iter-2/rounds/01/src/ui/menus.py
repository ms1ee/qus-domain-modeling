"""Multi-level command-line menus for guests, regular users and administrators."""
import os

from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS, LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD, MAX_BORROW_LIMIT
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_service import data_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.backup import backup_manager
from utils.database import db_manager
from utils.validators import validator
from ui.console import (
    MenuExit,
    ask,
    ask_valid,
    confirm,
    print_header,
    print_result,
    print_rows,
    run_menu,
)

BOOK_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"), ("Category", "Category"),
    ("Publisher", "Publisher"), ("PublishTime", "Pub. date"), ("NumStorage", "Stock"),
    ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved"),
]
BORROWED_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
                    ("DueDate", "Due date"), ("Overdue", "Overdue")]
RESERVED_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("BookingState", "Queue no.")]
HISTORY_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
                   ("ReturnTime", "Returned")]
LOAN_COLUMNS = [("StudentId", "Student ID"), ("Name", "Name"), ("BookId", "Book ID"),
                ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("DueDate", "Due date"),
                ("Overdue", "Overdue")]
FREQUENCY_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("Frequency", "Circulations")]
LOW_STOCK_COLUMNS = [("BookName", "Title"), ("BookId", "Book ID"), ("NumStorage", "Current stock")]

# (field, label, validator, optional)
BOOK_FIELDS = [
    ("book_name", "Title", validator.validate_book_name, False),
    ("auth", "Author", validator.validate_author, False),
    ("category", "Category", validator.validate_category, True),
    ("publisher", "Publisher", validator.validate_publisher, True),
    ("publish_time", "Publication date (YYYY-MM-DD)", validator.validate_optional_date, True),
    ("num_storage", "Stock quantity", validator.validate_non_negative_int, False),
]


def _result_line(result):
    print_result(result)


def _ask_book_id():
    return ask_valid("Book ID (/cancel to abort): ", validator.validate_book_id)


def _current_student_id():
    return auth_service.current_user.student_id


# ---------------------------------------------------------------- main menu

def main_menu():
    run_menu(
        "LIBRARY MANAGEMENT SYSTEM - MAIN MENU",
        [
            ("l", "User login", login_flow),
            ("r", "User registration", register_flow),
            ("i", "System information", show_system_info),
            ("x", "Exit system", exit_system),
        ],
        allow_back=False,
    )


def exit_system():
    raise MenuExit()


def login_flow():
    student_id = ask_valid("Student ID (/cancel to abort): ", validator.validate_student_id)
    if student_id is None:
        return
    password = ask_valid("Password: ", validator.validate_password)
    if password is None:
        return
    ok, message = auth_service.login(student_id, password)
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


def register_flow():
    print_header("USER REGISTRATION")
    student_id = ask_valid("Student ID (/cancel to abort): ", validator.validate_student_id)
    if student_id is None:
        return
    name = ask_valid("Name (1-20 characters): ", validator.validate_name)
    if name is None:
        return
    password = ask_valid("Password: ", validator.validate_password)
    if password is None:
        return
    confirmation = ask("Confirm password: ")
    if confirmation != password:
        print("  [FAILED] Passwords do not match.")
        return
    tel = ask_valid("Contact phone/e-mail (optional, Enter to skip): ", validator.validate_tel, allow_empty=True)
    if tel is None:
        return
    _result_line(user_service.register_user(student_id, name, password, tel or None))


def show_system_info():
    print_header("SYSTEM INFORMATION")
    connected = db_manager.test_connection()
    print(f"  Application      : Library Management System")
    print(f"  Database mode    : {db_mode_manager.mode}")
    print(f"  Database file    : {db_manager.db_path}")
    print(f"  Connection       : {'OK' if connected else 'FAILED'}")
    print(f"  Loan period      : {LOAN_PERIOD_DAYS} days")
    print(f"  Borrow limit     : {MAX_BORROW_LIMIT} books per user")
    print(f"  Low-stock level  : fewer than {LOW_STOCK_THRESHOLD} copies")
    print(f"  Log file         : {os.path.join(FILE_PATHS['log_dir'], 'system.log')}")
    print(f"  Backups stored   : {len(backup_manager.list_backups())}")
    summary = stats_service.get_summary()
    if summary:
        print(f"  Books / users    : {summary['total_books']} / {summary['total_users']}")
        print(f"  Active loans     : {summary['active_loans']}")
        print(f"  Reservations     : {summary['active_reservations']}")


# ---------------------------------------------------------------- user menu

def user_menu():
    user = auth_service.current_user
    run_menu(
        f"USER MENU - {user.name} ({user.student_id})",
        [
            ("o", "Borrow a book", borrow_flow),
            ("r", "Return a book", return_flow),
            ("v", "Reserve an out-of-stock book", reserve_flow),
            ("m", "My circulation records", my_records),
            ("s", "Search books", search_flow),
            ("d", "Book status and queue", book_status_flow),
        ],
    )


def borrow_flow():
    book_id = _ask_book_id()
    if book_id is None:
        return
    _result_line(borrow_service.borrow_book(_current_student_id(), book_id))


def return_flow():
    book_id = _ask_book_id()
    if book_id is None:
        return
    _result_line(borrow_service.return_book(_current_student_id(), book_id))


def reserve_flow():
    book_id = _ask_book_id()
    if book_id is None:
        return
    _result_line(borrow_service.reserve_book(_current_student_id(), book_id))


def my_records():
    records = borrow_service.get_user_records(_current_student_id())
    if records is None:
        print("  [FAILED] Could not load your circulation records.")
        return
    print_header("CURRENTLY BORROWED")
    print_rows(records["borrowed"], BORROWED_COLUMNS)
    print_header("RESERVATIONS")
    print_rows(records["reserved"], RESERVED_COLUMNS)
    print_header("HISTORY (RETURNED)")
    print_rows(records["history"], HISTORY_COLUMNS)


def search_flow():
    print("  Leave a field empty to skip it. At least one condition is required.")
    title = ask_valid("Title keyword: ", validator.validate_book_name, allow_empty=True)
    if title is None:
        return
    author = ask_valid("Author (exact): ", validator.validate_author, allow_empty=True)
    if author is None:
        return
    category = ask_valid("Category (exact): ", validator.validate_category, allow_empty=True)
    if category is None:
        return
    publisher = ask_valid("Publisher (exact): ", validator.validate_publisher, allow_empty=True)
    if publisher is None:
        return
    book_id = ask_valid("Book ID (exact): ", validator.validate_book_id, allow_empty=True)
    if book_id is None:
        return
    if not any([title, author, category, publisher, book_id]):
        print("  [INVALID] Enter at least one search condition.")
        return
    results = book_service.search_books(
        title=title or None,
        author=author or None,
        category=category or None,
        publisher=publisher or None,
        book_id=book_id or None,
    )
    print_rows(results, BOOK_COLUMNS)


def book_status_flow():
    book_id = _ask_book_id()
    if book_id is None:
        return
    status = borrow_service.get_book_status(book_id)
    if status is None:
        print("  [FAILED] Book not found or the query failed.")
        return
    book = status["book"]
    print_header(f"BOOK STATUS - {book['BookName']}")
    print_rows([book], BOOK_COLUMNS)
    print("  Active loans:")
    print_rows(status["loans"], [("StudentId", "Student ID"), ("Name", "Name"),
                                 ("BorrowTime", "Borrowed"), ("DueDate", "Due date"),
                                 ("Overdue", "Overdue")])
    print("  Reservation queue:")
    print_rows(status["reservations"], [("QueueNo", "Queue no."), ("StudentId", "Student ID"),
                                        ("Name", "Name")])


# ---------------------------------------------------------------- admin menu

def admin_menu():
    user = auth_service.current_user
    run_menu(
        f"ADMINISTRATOR MENU - {user.name} ({user.student_id})",
        [
            ("u", "User management", user_management_menu),
            ("k", "Book management", book_management_menu),
            ("c", "Circulation management", circulation_menu),
            ("s", "System statistics", statistics_menu),
            ("e", "Data import/export and backup", data_menu),
            ("m", "Regular user functions", user_menu),
        ],
    )


# ---- user management

def user_management_menu():
    run_menu(
        "USER MANAGEMENT",
        [
            ("l", "List all users", list_users),
            ("a", "Add user", register_flow),
            ("e", "Update user information", update_user_flow),
            ("d", "Delete user", delete_user_flow),
            ("p", "Change user permission", change_permission_flow),
        ],
    )


def list_users():
    users = user_service.get_all_users()
    rows = [{"StudentId": u.student_id, "Name": u.name, "Role": u.role, "Contact": u.tel or "-"}
            for u in users]
    print_rows(rows, [("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
                      ("Contact", "Contact")])


def _ask_existing_student_id():
    student_id = ask_valid("Student ID (/cancel to abort): ", validator.validate_student_id)
    if student_id is None:
        return None
    if user_service.get_user_by_id(student_id) is None:
        print("  [FAILED] User not found.")
        return None
    return student_id


def update_user_flow():
    student_id = _ask_existing_student_id()
    if student_id is None:
        return
    name = ask_valid("New name (Enter to keep): ", validator.validate_name, allow_empty=True)
    if name is None:
        return
    password = ask_valid("New password (Enter to keep): ", validator.validate_password, allow_empty=True)
    if password is None:
        return
    tel = ask_valid("New contact (Enter to keep): ", validator.validate_tel, allow_empty=True)
    if tel is None:
        return
    _result_line(user_service.update_user(student_id, name=name or None,
                                          password=password or None, tel=tel or None))


def delete_user_flow():
    student_id = _ask_existing_student_id()
    if student_id is None:
        return
    if student_id == _current_student_id():
        print("  [FAILED] You cannot delete the account you are logged in with.")
        return
    if not confirm(f"Delete user {student_id}? Their history will be removed. This cannot be undone."):
        print("  Deletion cancelled.")
        return
    _result_line(user_service.delete_user(student_id))


def change_permission_flow():
    student_id = _ask_existing_student_id()
    if student_id is None:
        return
    role = ask_valid("New role (1 = administrator, 0 = regular user): ",
                     lambda v: (v in ("0", "1"), "Enter 1 for administrator or 0 for regular user."))
    if role is None:
        return
    if student_id == _current_student_id() and role == "0":
        print("  [FAILED] You cannot remove your own administrator role.")
        return
    _result_line(user_service.set_user_permission(student_id, role == "1"))


# ---- book management

def book_management_menu():
    run_menu(
        "BOOK MANAGEMENT",
        [
            ("a", "Add book", add_book_flow),
            ("u", "Update book information", update_book_flow),
            ("d", "Delete book", delete_book_flow),
            ("l", "List all books", list_books),
            ("s", "Search books", search_flow),
        ],
    )


def add_book_flow():
    print_header("ADD BOOK")
    book_name = ask_valid("Title (1-30 characters): ", validator.validate_book_name)
    if book_name is None:
        return
    book_id = ask_valid("Book ID (ISBN recommended): ", validator.validate_book_id)
    if book_id is None:
        return
    author = ask_valid("Author (1-20 characters): ", validator.validate_author)
    if author is None:
        return
    category = ask_valid("Category (optional, up to 10): ", validator.validate_category, allow_empty=True)
    if category is None:
        return
    publisher = ask_valid("Publisher (optional, up to 30): ", validator.validate_publisher, allow_empty=True)
    if publisher is None:
        return
    publish_time = ask_valid("Publication date (YYYY-MM-DD, optional): ",
                             validator.validate_optional_date, allow_empty=True)
    if publish_time is None:
        return
    stock = ask_valid("Stock quantity (non-negative integer): ", validator.validate_non_negative_int)
    if stock is None:
        return
    _result_line(book_service.add_book(
        book_name=book_name, book_id=book_id, auth=author, category=category or None,
        publisher=publisher or None, publish_time=publish_time or None, num_storage=stock,
    ))


def update_book_flow():
    book_id = ask_valid("Book ID to update (/cancel to abort): ", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  [FAILED] Book not found.")
        return
    print_rows([book.to_dict()], BOOK_COLUMNS)
    for number, (_, label, _, _) in enumerate(BOOK_FIELDS, start=1):
        print(f"   {number}. {label}")
    choice = ask("Field number to change (Enter to cancel): ")
    if not choice.isdigit() or not 1 <= int(choice) <= len(BOOK_FIELDS):
        print("  Update cancelled.")
        return
    field, label, checker, optional = BOOK_FIELDS[int(choice) - 1]
    value = ask_valid(f"New {label}: ", checker, allow_empty=optional)
    if value is None:
        return
    _result_line(book_service.update_book(book_id, **{field: value}))


def delete_book_flow():
    book_id = ask_valid("Book ID to delete (/cancel to abort): ", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  [FAILED] Book not found.")
        return
    if not confirm(f"Delete '{book.book_name}' (ID: {book_id})? This cannot be undone."):
        print("  Deletion cancelled.")
        return
    _result_line(book_service.delete_book(book_id))


def list_books():
    books = book_service.get_all_books()
    print_rows([book.to_dict() for book in books], BOOK_COLUMNS)


# ---- circulation management

def circulation_menu():
    run_menu(
        "CIRCULATION MANAGEMENT",
        [
            ("a", "View all active loans (overdue flags)", view_active_loans),
            ("v", "Book status and reservation queue", book_status_flow),
            ("p", "Process a return for a user", admin_return_flow),
        ],
    )


def view_active_loans():
    loans = borrow_service.get_all_active_loans()
    print_header("ACTIVE LOANS")
    print_rows(loans, LOAN_COLUMNS)


def admin_return_flow():
    student_id = ask_valid("Student ID (/cancel to abort): ", validator.validate_student_id)
    if student_id is None:
        return
    book_id = _ask_book_id()
    if book_id is None:
        return
    _result_line(borrow_service.return_book(student_id, book_id))


# ---- statistics

def statistics_menu():
    run_menu(
        "SYSTEM STATISTICS",
        [
            ("s", "Overall summary", show_summary),
            ("w", f"Low-stock books (fewer than {LOW_STOCK_THRESHOLD})", show_low_stock),
            ("f", "Circulation frequency ranking", show_frequency),
            ("c", "Generate statistical charts (PNG)", generate_charts_flow),
        ],
    )


def show_summary():
    summary = stats_service.get_summary()
    if not summary:
        print("  [FAILED] Could not compute statistics.")
        return
    print_header("OVERALL SUMMARY")
    print(f"  Total book titles     : {summary['total_books']}")
    print(f"  Total copies in stock : {summary['total_copies']}")
    print(f"  Total users           : {summary['total_users']}")
    print(f"  Current loans         : {summary['active_loans']}")
    print(f"  Current reservations  : {summary['active_reservations']}")


def show_low_stock():
    print_header(f"BOOKS WITH INSUFFICIENT STOCK (< {LOW_STOCK_THRESHOLD})")
    print_rows(stats_service.get_low_stock_books(), LOW_STOCK_COLUMNS)


def show_frequency():
    print_header("CIRCULATION FREQUENCY (DESCENDING)")
    print_rows(stats_service.get_circulation_frequency(), FREQUENCY_COLUMNS)


def generate_charts_flow():
    paths = stats_service.generate_charts()
    if not paths:
        print("  [FAILED] No charts were generated (no data or a rendering error).")
        return
    for path in paths:
        print(f"  [OK] Chart saved: {path}")


# ---- data import/export and backup

def data_menu():
    run_menu(
        "DATA IMPORT / EXPORT AND BACKUP",
        [
            ("x", "Export user data (CSV)", export_users_flow),
            ("y", "Export book data (JSON)", export_books_flow),
            ("i", "Import book data (JSON or CSV)", import_books_flow),
            ("n", "Import user data (JSON or CSV)", import_users_flow),
            ("k", "Create database backup", backup_flow),
            ("z", "Restore database from backup", restore_flow),
        ],
    )


def _report_path(path, label):
    if path:
        print(f"  [OK] {label} exported to: {path}")
    else:
        print(f"  [FAILED] {label} export failed. Check the file permissions and the data folder.")


def export_users_flow():
    _report_path(data_service.export_users_csv(), "User data")


def export_books_flow():
    _report_path(data_service.export_books_json(), "Book data")


def import_books_flow():
    path = ask("Path to a .json or .csv book file (Enter to cancel): ")
    if not path:
        return
    _result_line(data_service.import_books(path))


def import_users_flow():
    path = ask("Path to a .json or .csv user file (Enter to cancel): ")
    if not path:
        return
    _result_line(data_service.import_users(path))


def backup_flow():
    path = backup_manager.create_backup()
    if path:
        print(f"  [OK] Backup created: {path}")
    else:
        print("  [FAILED] Backup could not be created.")


def restore_flow():
    backups = backup_manager.list_backups()
    if not backups:
        print("  No backups found in data/backup.")
        return
    for number, path in enumerate(backups, start=1):
        print(f"   {number}. {os.path.basename(path)}")
    choice = ask("Backup number to restore (Enter to cancel): ")
    if not choice.isdigit() or not 1 <= int(choice) <= len(backups):
        print("  Restore cancelled.")
        return
    if not confirm("Restoring replaces the current database with the backup. Continue?"):
        print("  Restore cancelled.")
        return
    if backup_manager.restore_backup(backups[int(choice) - 1]):
        print("  [OK] Database restored successfully.")
    else:
        print("  [FAILED] Restore failed. The current database was not modified.")
