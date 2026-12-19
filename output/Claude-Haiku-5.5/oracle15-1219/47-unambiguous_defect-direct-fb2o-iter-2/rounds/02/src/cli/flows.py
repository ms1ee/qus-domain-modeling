"""Interactive flows that connect menus with the service layer."""
import functools
import os

from cli.console import (
    CancelInput,  # noqa: F401
    ask,
    ask_password,
    confirm_action,
    pause,  # noqa: F401
    print_header,
    print_result,
    print_rows,
    read_line,
)
from config.database_mode import db_mode_manager
from config.settings import APP_VERSION, FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_service import data_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.backup import BACKUP_PREFIX, backup_manager
from utils.database import db_manager
from utils.validators import validator

BOOK_COLUMNS = ["BookId", "BookName", "Auth", "Category", "Publisher", "PublishTime",
                "NumStorage", "NumCanBorrow", "NumBookinged"]
SEARCH_OPTIONS = {"1": "title", "2": "author", "3": "category", "4": "id", "5": "publisher"}


def admin_only(func):
    """Permission check: the wrapped flow runs only for administrators."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_admin():
            print_result(False, "Permission denied: administrator access required.")
            return None
        return func(*args, **kwargs)
    return wrapper


def _current_sid():
    user = auth_service.current_user
    return user["StudentId"] if user else None


def _valid_choice(value):
    return (value in SEARCH_OPTIONS, "Enter a number between 1 and 5.")


# ---------------------------------------------------------------- general flows

def register_flow():
    print_header("USER REGISTRATION")
    print("Fields: student ID, name, password, contact (optional).")
    sid = ask("Student ID (4-10 letters/digits)", validator.validate_student_id)
    name = ask("Name", validator.validate_name)
    password = ask_password("Password (6-20 characters)", validator.validate_password)
    confirm = ask_password("Confirm password")
    if confirm != password:
        print_result(False, "Passwords do not match. Registration cancelled.")
        return None
    tel = ask("Contact (phone or email, optional)", validator.validate_tel, allow_empty=True)
    ok, msg = user_service.register_user(sid, name, password, tel or None)
    print_result(ok, msg)
    return None


def system_info_flow():
    print_header("SYSTEM INFORMATION")
    print(f"Version        : {APP_VERSION}")
    print(f"Database mode  : {db_mode_manager.current_mode or 'unknown'}")
    print(f"Database file  : {db_manager.db_path}")
    print(f"Connection     : {'OK' if db_manager.test_connection() else 'FAILED'}")
    stats = stats_service.get_overview()
    print(f"Books          : {stats['total_books']}")
    print(f"Users          : {stats['total_users']}")
    print(f"Active loans   : {stats['active_loans']}")
    print(f"Reservations   : {stats['reservations']}")
    print(f"Log file       : {FILE_PATHS['log_file']}")
    print(f"Charts folder  : {FILE_PATHS['charts_dir']}")
    print(f"Backup folder  : {FILE_PATHS['backup_dir']}")
    return None


def borrow_flow(student_id=None):
    sid = student_id or _current_sid()
    bid = ask("Book ID", validator.validate_book_id)
    ok, msg = borrow_service.borrow_book(sid, bid)
    print_result(ok, msg)
    return None


def return_flow(student_id=None):
    sid = student_id or _current_sid()
    bid = ask("Book ID", validator.validate_book_id)
    ok, msg = borrow_service.return_book(sid, bid)
    print_result(ok, msg)
    return None


def reserve_flow(student_id=None):
    sid = student_id or _current_sid()
    bid = ask("Book ID", validator.validate_book_id)
    ok, msg = borrow_service.reserve_book(sid, bid)
    print_result(ok, msg)
    return None


def cancel_reservation_flow(student_id=None):
    sid = student_id or _current_sid()
    bid = ask("Book ID", validator.validate_book_id)
    ok, msg = borrow_service.cancel_reservation(sid, bid)
    print_result(ok, msg)
    return None


def history_flow(student_id=None):
    sid = student_id or _current_sid()
    history = borrow_service.get_user_history(sid)
    if history is None:
        print_result(False, "Unable to load circulation history.")
        return None
    print_header("CURRENTLY BORROWED")
    print_rows(history["borrowed"], ["BookId", "BookName", "BorrowTime", "DueDate", "Status"])
    print_header("RESERVATIONS")
    print_rows(history["reservations"], ["BookId", "BookName", "Queue"])
    print_header("PAST RECORDS")
    print_rows(history["history"], ["BookId", "BookName", "BorrowTime", "ReturnTime", "Status"])
    return None


def search_flow():
    print_header("SEARCH BOOKS")
    print("  1. Title (fuzzy match)\n  2. Author (exact)\n  3. Category (exact)\n"
          "  4. Book ID (exact)\n  5. Publisher (exact)")
    choice = ask("Choose search type (1-5)", _valid_choice)
    keyword = ask("Keyword", lambda v: (len(v) <= 30, "Keyword must not exceed 30 characters."))
    kind = SEARCH_OPTIONS[choice]
    if kind == "title":
        rows = book_service.search_by_title(keyword)
    elif kind == "author":
        rows = book_service.search_by_author(keyword)
    elif kind == "category":
        rows = book_service.search_by_category(keyword)
    elif kind == "id":
        rows = book_service.search_by_id(keyword)
    else:
        rows = book_service.search_by_publisher(keyword)
    print_rows(rows, BOOK_COLUMNS)
    return None


def book_status_flow():
    print_header("BOOK STATUS")
    bid = ask("Book ID", validator.validate_book_id)
    status = book_service.get_book_status(bid)
    if status is None:
        print_result(False, "Book not found.")
        return None
    print_rows([status["book"]], BOOK_COLUMNS)
    print_header("CURRENT LOANS")
    print_rows(status["loans"], ["StudentId", "Name", "BorrowTime"])
    print_header("RESERVATION QUEUE")
    print_rows(status["reservations"], ["QueuePosition", "StudentId", "Name"])
    return None


# ---------------------------------------------------------------- administrator flows

@admin_only
def list_users_flow():
    users = user_service.get_all_users()
    rows = [
        {
            "StudentId": u["StudentId"],
            "Name": u["Name"],
            "Role": "Administrator" if u["IsAdmin"] else "Regular user",
            "tel": u["tel"],
            "CreateTime": u["CreateTime"],
        }
        for u in users
    ]
    print_rows(rows, ["StudentId", "Name", "Role", "tel", "CreateTime"])
    return None


@admin_only
def update_user_flow():
    sid = ask("Student ID of the user to update", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_result(False, "User not found.")
        return None
    print(f"Current: name={user['Name']}, contact={user['tel'] or '-'}, "
          f"role={'Administrator' if user['IsAdmin'] else 'Regular user'}")
    name = ask("New name (leave empty to keep)", validator.validate_name, allow_empty=True)
    tel = ask("New contact (leave empty to keep)", validator.validate_tel, allow_empty=True)
    password = ask_password("New password (leave empty to keep)", validator.validate_password, allow_empty=True)
    ok, msg = user_service.update_user(
        sid,
        name=name or None,
        password=password or None,
        tel=tel or None,
    )
    print_result(ok, msg)
    return None


@admin_only
def change_role_flow():
    sid = ask("Student ID of the user", validator.validate_student_id)
    answer = ask("Make this user an administrator? (y/n)", lambda v: (v.lower() in ("y", "n"), "Enter y or n."))
    ok, msg = user_service.set_admin_flag(sid, answer.lower() == "y")
    print_result(ok, msg)
    return None


@admin_only
def delete_user_flow():
    sid = ask("Student ID of the user to delete", validator.validate_student_id)
    if sid == _current_sid():
        print_result(False, "You cannot delete the account you are logged in with.")
        return None
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_result(False, "User not found.")
        return None
    if not confirm_action(f"Delete user '{user['Name']}' ({sid}) and all of their circulation records?"):
        print("Deletion cancelled.")
        return None
    ok, msg = user_service.delete_user(sid)
    print_result(ok, msg)
    return None


@admin_only
def add_book_flow():
    print_header("ADD BOOK")
    title = ask("Book title", validator.validate_book_title)
    bid = ask("Book ID (ISBN recommended)", validator.validate_book_id)
    author = ask("Author", validator.validate_author)
    category = ask("Category (optional)", validator.validate_category, allow_empty=True)
    publisher = ask("Publisher (optional)", validator.validate_publisher, allow_empty=True)
    publish_time = ask("Publication date YYYY-MM-DD (optional)", validator.validate_date, allow_empty=True)
    stock = ask("Stock quantity", validator.validate_non_negative_int)
    ok, msg = book_service.add_book(
        title, bid, author,
        category=category or None,
        publisher=publisher or None,
        publish_time=publish_time or None,
        num_storage=int(stock),
    )
    print_result(ok, msg)
    return None


@admin_only
def update_book_flow():
    bid = ask("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print_result(False, "Book not found.")
        return None
    print_rows([book], BOOK_COLUMNS)
    print("Leave a field empty to keep its current value.")
    updates = {}
    title = ask("New title", validator.validate_book_title, allow_empty=True)
    if title:
        updates["BookName"] = title
    author = ask("New author", validator.validate_author, allow_empty=True)
    if author:
        updates["Auth"] = author
    category = ask("New category", validator.validate_category, allow_empty=True)
    if category:
        updates["Category"] = category
    publisher = ask("New publisher", validator.validate_publisher, allow_empty=True)
    if publisher:
        updates["Publisher"] = publisher
    publish_time = ask("New publication date YYYY-MM-DD", validator.validate_date, allow_empty=True)
    if publish_time:
        updates["PublishTime"] = publish_time
    stock = ask("New stock quantity", validator.validate_non_negative_int, allow_empty=True)
    if stock:
        updates["NumStorage"] = stock
    if not updates:
        print("No changes entered.")
        return None
    ok, msg = book_service.update_book(bid, updates)
    print_result(ok, msg)
    return None


@admin_only
def delete_book_flow():
    bid = ask("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print_result(False, "Book not found.")
        return None
    print_rows([book], BOOK_COLUMNS)
    if not confirm_action(f"Delete book '{book['BookName']}' ({bid})?"):
        print("Deletion cancelled.")
        return None
    ok, msg = book_service.delete_book(bid)
    print_result(ok, msg)
    return None


@admin_only
def list_books_flow():
    print_rows(book_service.get_all_books(), BOOK_COLUMNS)
    return None


@admin_only
def circulation_overview_flow():
    loans, reservations = borrow_service.get_active_circulation()
    print_header("ACTIVE LOANS")
    print_rows(loans, ["StudentId", "Name", "BookId", "BookName", "BorrowTime"])
    print_header("RESERVATION QUEUES")
    print_rows(reservations, ["BookId", "QueuePosition", "StudentId", "Name", "BookName"])
    return None


@admin_only
def on_behalf_of(action):
    """Ask for a student ID and run a circulation action on that student's behalf."""
    sid = ask("Student ID", validator.validate_student_id)
    return action(sid)


@admin_only
def overview_stats_flow():
    stats = stats_service.get_overview()
    print_header("SYSTEM STATISTICS")
    print(f"Total books         : {stats['total_books']}")
    print(f"Total users         : {stats['total_users']}")
    print(f"Current loans       : {stats['active_loans']}")
    print(f"Current reservations: {stats['reservations']}")
    print(f"Total stock         : {stats['total_stock']}")
    print(f"Low-stock titles    : {stats['low_stock']}")
    return None


@admin_only
def low_stock_flow():
    print_header("LOW STOCK BOOKS (fewer than 3 copies)")
    print_rows(stats_service.get_low_stock_books(), ["BookId", "BookName", "NumStorage"])
    return None


@admin_only
def frequency_flow():
    print_header("CIRCULATION FREQUENCY")
    print_rows(stats_service.get_circulation_frequency(), ["BookId", "BookName", "Times"])
    return None


@admin_only
def charts_flow():
    paths = stats_service.generate_charts()
    if not paths:
        print_result(False, "No charts were generated (no data, or a rendering error occurred).")
        return None
    for path in paths:
        print_result(True, f"Chart saved: {path}")
    return None


@admin_only
def export_users_flow():
    ok, msg = data_service.export_users_csv()
    print_result(ok, msg)
    return None


@admin_only
def export_books_flow():
    ok, msg = data_service.export_books_json()
    print_result(ok, msg)
    return None


@admin_only
def import_flow():
    print("  1. Import books\n  2. Import users")
    kind = ask("Choose data type (1-2)", lambda v: (v in ("1", "2"), "Enter 1 or 2."))
    path = ask("Path to a .json or .csv file")
    if kind == "1":
        ok, msg = data_service.import_books(path)
    else:
        ok, msg = data_service.import_users(path)
    print_result(ok, msg)
    return None


@admin_only
def backup_now_flow():
    path = backup_manager.create_backup()
    if path:
        print_result(True, f"Backup created: {path}")
    else:
        print_result(False, "Backup failed. Check the log for details.")
    return None


@admin_only
def restore_flow():
    backups = backup_manager.list_backups()
    if not backups:
        print_result(False, "No backup files found in the backup folder.")
        return None
    print("Available backups:")
    for name in backups[:20]:
        print(f"  {name}")
    name = ask("Backup file name to restore")
    if os.path.basename(name) != name or not name.startswith(BACKUP_PREFIX):
        print_result(False, "Invalid backup file name.")
        return None
    if not confirm_action("Restoring will overwrite the current database contents."):
        print("Restore cancelled.")
        return None
    path = os.path.join(FILE_PATHS["backup_dir"], name)
    ok = backup_manager.restore_backup(path)
    print_result(ok, "Database restored from backup." if ok else "Restore failed. Check the file and the log.")
    return None


@admin_only
def view_logs_flow():
    path = FILE_PATHS["log_file"]
    try:
        with open(path, encoding="utf-8") as handle:
            lines = handle.readlines()[-30:]
    except FileNotFoundError:
        print_result(False, "The log file does not exist yet.")
        return None
    except PermissionError:
        print_result(False, "Permission denied while reading the log file.")
        return None
    except OSError:
        print_result(False, "Unable to read the log file.")
        return None
    print("".join(lines) if lines else "The log file is empty.")
    return None


@admin_only
def table_structure_flow():
    for table, columns in db_manager.describe_tables().items():
        print_header(f"TABLE: {table}")
        for col in columns:
            flags = []
            if col.get("pk"):
                flags.append("PRIMARY KEY")
            if col.get("notnull"):
                flags.append("NOT NULL")
            print(f"  {col['name']:<14} {str(col['type']):<14} {' '.join(flags)}")
    return None
