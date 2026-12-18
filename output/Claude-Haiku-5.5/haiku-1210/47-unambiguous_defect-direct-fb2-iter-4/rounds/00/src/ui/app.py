"""Interactive application: main menu, role-based menus and operation flows."""
import functools
import os

from config.database_mode import db_mode_manager
from config.settings import (
    ADMIN_BORROW_LIMIT,
    FILE_PATHS,
    LOAN_PERIOD_DAYS,
    LOW_STOCK_THRESHOLD,
    USER_BORROW_LIMIT,
)
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.io_service import io_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.database import db_manager
from utils.logger import log_error
from utils.validators import validator
from ui.console import (
    ACTIVE_LOAN_COLUMNS,
    BOOK_COLUMNS,
    Cancelled,
    ExitRequested,
    FREQUENCY_COLUMNS,
    LOAN_COLUMNS,
    LOAN_STATUS_COLUMNS,
    LOW_STOCK_COLUMNS,
    HISTORY_COLUMNS,
    QUEUE_COLUMNS,
    RESERVATION_COLUMNS,
    RESERVATION_STATUS_COLUMNS,
    USER_COLUMNS,
    ask,
    ask_keep,
    ask_password,
    confirm,
    pause,
    print_header,
    print_table,
    read_line,
    show_menu,
)

MAIN_OPTIONS = [("l", "Log in"), ("r", "Register a new account"), ("i", "System information")]
USER_OPTIONS = [
    ("w", "Borrow a book"),
    ("t", "Return a book"),
    ("v", "Reserve a book"),
    ("x", "Cancel my reservation"),
    ("s", "Search books"),
    ("d", "Book status"),
    ("m", "My borrowing records"),
]
ADMIN_OPTIONS = [
    ("u", "User management"),
    ("k", "Book management"),
    ("c", "Circulation management"),
    ("s", "System statistics & charts"),
    ("e", "Data import / export"),
    ("a", "Backup & recovery"),
    ("g", "Regular user functions"),
]
BOOK_OPTIONS = [
    ("a", "Add a book"),
    ("u", "Update a book"),
    ("d", "Delete a book"),
    ("l", "List all books"),
    ("s", "Search books"),
    ("t", "Book status"),
]
USER_MGMT_OPTIONS = [
    ("l", "List all users"),
    ("n", "Register a new user"),
    ("v", "View user details"),
    ("u", "Update user information"),
    ("r", "Change user role"),
    ("d", "Delete a user"),
]
CIRCULATION_OPTIONS = [
    ("l", "Active loans"),
    ("o", "Overdue loans"),
    ("r", "Reservation queues"),
    ("w", "Borrow on behalf of a user"),
    ("t", "Return on behalf of a user"),
    ("c", "Cancel a reservation"),
]
STATS_OPTIONS = [
    ("s", "Summary statistics & low stock"),
    ("f", "Circulation frequency ranking"),
    ("c", "Generate statistical charts"),
]
DATA_OPTIONS = [
    ("u", "Export users (CSV)"),
    ("j", "Export books (JSON)"),
    ("v", "Export books (CSV)"),
    ("i", "Import users (JSON/CSV)"),
    ("m", "Import books (JSON/CSV)"),
]
BACKUP_OPTIONS = [
    ("n", "Create backup now"),
    ("l", "List backups"),
    ("r", "Restore from a backup"),
]
SEARCH_FIELDS = {
    "1": ("title", "Book title keyword (fuzzy)"),
    "2": ("author", "Author name (exact)"),
    "3": ("category", "Category (exact)"),
    "4": ("book_id", "Book ID (exact)"),
    "5": ("publisher", "Publisher (exact)"),
}


def cancellable(func):
    """Turn '!' cancellations into a message and keep the program running on unexpected errors."""

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except Cancelled:
            print("Operation cancelled.")
        except ExitRequested:
            raise
        except Exception as exc:  # the program must not crash on unexpected errors
            log_error(func.__name__, repr(exc))
            print("An unexpected error occurred. The operation was not completed.")
    return wrapper


def _run_menu(title, options, actions, back_label="Back"):
    while True:
        choice = show_menu(title, options, back_key="b", back_label=back_label)
        if choice == "b":
            return
        action = actions.get(choice)
        if action is not None:
            action()


def _current_id() -> str:
    return auth_service.current_student_id()


def _with_role(users):
    result = []
    for user in users:
        row = dict(user)
        row["RoleText"] = "Administrator" if int(row.get("IsAdmin") or 0) == 1 else "Regular"
        result.append(row)
    return result


def _ask_new_password() -> str:
    while True:
        first = ask_password("Password (6-32 characters, no spaces)")
        ok, err = validator.validate_password(first)
        if not ok:
            print(f"Invalid input: {err}")
            continue
        second = ask_password("Confirm password")
        if first != second:
            print("Passwords do not match. Please try again.")
            continue
        return first


# ---------------------------------------------------------------- entry / main menu

def run():
    """Main loop of the application."""
    while True:
        choice = show_menu("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", MAIN_OPTIONS,
                           back_key="q", back_label="Exit system")
        if choice == "q":
            if confirm("Exit the library management system?"):
                print("Thank you for using the library management system. Goodbye!")
                return
        elif choice == "l":
            login_flow()
        elif choice == "r":
            register_flow()
        elif choice == "i":
            system_info_screen()


@cancellable
def login_flow():
    print_header("LOGIN")
    print("Type ! at any prompt to cancel.")
    sid = ask("Student ID", validator.validate_student_id)
    password = ask_password("Password")
    ok, message = auth_service.login(sid, password)
    print(message)
    if not ok:
        pause()
        return
    if auth_service.is_admin():
        admin_menu()
    else:
        user_menu()
    auth_service.logout()
    print("You have been logged out.")


@cancellable
def register_flow():
    print_header("NEW USER REGISTRATION")
    print("Type ! at any prompt to cancel.")
    sid = ask("Student ID (4-20 letters/digits)", validator.validate_student_id)
    name = ask("Name (1-20 characters)", validator.validate_name)
    password = _ask_new_password()
    tel = ask("Contact phone/email (optional)", validator.validate_contact, optional=True)
    ok, message = user_service.register_user(sid, name, password, tel or None)
    print(message)
    pause()


def system_info_screen():
    print_header("SYSTEM INFORMATION")
    print(f"Database mode   : {db_mode_manager.current_mode}")
    print(f"Database file   : {db_manager.db_path}")
    print(f"Connection      : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"Loan period     : {LOAN_PERIOD_DAYS} days")
    print(f"Borrow limits   : regular {USER_BORROW_LIMIT}, administrator {ADMIN_BORROW_LIMIT}")
    print(f"Low-stock alarm : stock below {LOW_STOCK_THRESHOLD}")
    print(f"Log file        : {FILE_PATHS['log_file']}")
    print(f"Charts folder   : {FILE_PATHS['charts_dir']}")
    print(f"Backup folder   : {FILE_PATHS['backup_dir']}")
    print(f"Export folder   : {FILE_PATHS['export_dir']}")
    print("Help            : available from any menu by typing h")
    pause()


# ---------------------------------------------------------------- regular user functions

def user_menu(back_label="Logout"):
    title = f"USER MENU - {auth_service.current_user['Name']} ({_current_id()})"
    actions = {
        "w": borrow_flow,
        "t": return_flow,
        "v": reserve_flow,
        "x": cancel_reservation_flow,
        "s": search_flow,
        "d": status_flow,
        "m": records_flow,
    }
    _run_menu(title, USER_OPTIONS, actions, back_label=back_label)


@cancellable
def borrow_flow():
    print_header("BORROW A BOOK")
    bid = ask("Book ID", validator.validate_book_id)
    _, message = _ok_message(borrow_service.borrow_book(_current_id(), bid))
    print(message)
    pause()


@cancellable
def return_flow():
    print_header("RETURN A BOOK")
    bid = ask("Book ID", validator.validate_book_id)
    _, message = _ok_message(borrow_service.return_book(_current_id(), bid))
    print(message)
    pause()


@cancellable
def reserve_flow():
    print_header("RESERVE A BOOK")
    bid = ask("Book ID", validator.validate_book_id)
    _, message = _ok_message(borrow_service.reserve_book(_current_id(), bid))
    print(message)
    pause()


@cancellable
def cancel_reservation_flow():
    print_header("CANCEL RESERVATION")
    bid = ask("Book ID", validator.validate_book_id)
    _, message = _ok_message(borrow_service.cancel_reservation(_current_id(), bid))
    print(message)
    pause()


def _ok_message(result):
    ok, message = result
    return ok, message


@cancellable
def search_flow():
    print_header("SEARCH BOOKS")
    for key, (_, label) in SEARCH_FIELDS.items():
        print(f"  [{key}] {label}")
    choice = read_line("Choose a search type: ").strip()
    if choice not in SEARCH_FIELDS:
        print("Invalid search type.")
        pause()
        return
    field, label = SEARCH_FIELDS[choice]
    keyword = ask(f"Enter {label}")
    results = book_service.search_books(**{field: keyword})
    print_table(BOOK_COLUMNS, results)
    pause()


@cancellable
def status_flow():
    print_header("BOOK STATUS")
    bid = ask("Book ID", validator.validate_book_id)
    status = book_service.get_book_status(bid)
    if status is None:
        print("Book not found.")
        pause()
        return
    book = status["book"]
    print_header(f"BOOK STATUS - {book['BookName']}")
    stock = int(book["NumStorage"] or 0)
    available = int(book["NumCanBorrow"] or 0)
    print(f"Book ID        : {book['BookId']}")
    print(f"Title          : {book['BookName']}")
    print(f"Author         : {book['Auth']}")
    print(f"Category       : {book['Category'] or '-'}")
    print(f"Publisher      : {book['Publisher'] or '-'}")
    print(f"Published      : {book['PublishTime'] or '-'}")
    print(f"Total stock    : {stock}")
    print(f"Available      : {available}")
    print(f"On loan        : {stock - available}")
    print(f"Reservations   : {book['NumBookinged']}")
    print("\nCurrent loans:")
    print_table(LOAN_STATUS_COLUMNS, status["loans"])
    print("\nReservation queue:")
    print_table(RESERVATION_STATUS_COLUMNS, status["reservations"])
    pause()


@cancellable
def records_flow():
    print_header("MY BORROWING RECORDS")
    records = borrow_service.get_user_records(_current_id())
    if records is None:
        print("Records are unavailable right now. Please try again later.")
        pause()
        return
    print("\n-- Currently borrowed --")
    print_table(LOAN_COLUMNS, records["current"])
    print("\n-- Reservations --")
    print_table(RESERVATION_COLUMNS, records["reservations"])
    print("\n-- History (returned) --")
    print_table(HISTORY_COLUMNS, records["history"])
    pause()


# ---------------------------------------------------------------- administrator

def admin_menu():
    actions = {
        "u": user_mgmt_menu,
        "k": book_menu,
        "c": circulation_menu,
        "s": stats_menu,
        "e": data_menu,
        "a": backup_menu,
        "g": lambda: user_menu(back_label="Back"),
    }
    _run_menu(f"ADMINISTRATOR MENU - {auth_service.current_user['Name']}", ADMIN_OPTIONS, actions, back_label="Logout")


def book_menu():
    actions = {
        "a": add_book_flow,
        "u": update_book_flow,
        "d": delete_book_flow,
        "l": list_books_flow,
        "s": search_flow,
        "t": status_flow,
    }
    _run_menu("BOOK MANAGEMENT", BOOK_OPTIONS, actions)


@cancellable
def add_book_flow():
    print_header("ADD A BOOK")
    print("Type ! at any prompt to cancel.")
    title = ask("Book title (1-30 characters)", validator.validate_book_title)
    bid = ask("Book ID (letters, digits, hyphen; ISBN recommended)", validator.validate_book_id)
    author = ask("Author (1-20 characters)", validator.validate_author)
    category = ask("Category (optional, max 10)", validator.validate_category, optional=True)
    publisher = ask("Publisher (optional, max 30)", validator.validate_publisher, optional=True)
    publish = ask("Publication date YYYY-MM-DD (optional)", validator.validate_optional_date, optional=True)
    stock = ask("Stock quantity", validator.validate_non_negative_int)
    _, message = book_service.add_book(title, bid, author, category or None,
                                       publisher or None, publish or None, stock)
    print(message)
    pause()


@cancellable
def update_book_flow():
    print_header("UPDATE A BOOK")
    bid = ask("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("Book not found.")
        pause()
        return
    print_table(BOOK_COLUMNS, [book])
    title = ask_keep("Title", book["BookName"], validator.validate_book_title)
    author = ask_keep("Author", book["Auth"], validator.validate_author)
    category = ask_keep("Category", book["Category"], validator.validate_category)
    publisher = ask_keep("Publisher", book["Publisher"], validator.validate_publisher)
    publish = ask_keep("Publication date", book["PublishTime"], validator.validate_optional_date)
    stock = ask_keep("Stock quantity", book["NumStorage"], validator.validate_non_negative_int)
    _, message = book_service.update_book(
        bid, book_name=title, auth=author, category=category,
        publisher=publisher, publish_time=publish, num_storage=stock,
    )
    print(message)
    pause()


@cancellable
def delete_book_flow():
    print_header("DELETE A BOOK")
    bid = ask("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("Book not found.")
        pause()
        return
    print_table(BOOK_COLUMNS, [book])
    if not confirm(f"Delete book '{book['BookName']}' ({bid})? This cannot be undone."):
        print("Deletion cancelled.")
        pause()
        return
    _, message = book_service.delete_book(bid)
    print(message)
    pause()


@cancellable
def list_books_flow():
    print_header("ALL BOOKS")
    print_table(BOOK_COLUMNS, book_service.get_all_books())
    pause()


def user_mgmt_menu():
    actions = {
        "l": list_users_flow,
        "n": register_flow,
        "v": view_user_flow,
        "u": update_user_flow,
        "r": change_role_flow,
        "d": delete_user_flow,
    }
    _run_menu("USER MANAGEMENT", USER_MGMT_OPTIONS, actions)


@cancellable
def list_users_flow():
    print_header("ALL USERS")
    print_table(USER_COLUMNS, _with_role(user_service.get_all_users()))
    pause()


@cancellable
def view_user_flow():
    sid = ask("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        pause()
        return
    print_table(USER_COLUMNS, _with_role([user]))
    records = borrow_service.get_user_records(sid)
    if records is not None:
        print(f"Currently borrowed: {len(records['current'])}   Reservations: {len(records['reservations'])}")
    pause()


@cancellable
def update_user_flow():
    print_header("UPDATE USER")
    sid = ask("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        pause()
        return
    name = ask_keep("Name", user["Name"], validator.validate_name)
    tel = ask_keep("Contact", user["tel"], validator.validate_contact)
    new_password = None
    if read_line("Change password? (y/N): ").strip().lower() in ("y", "yes"):
        new_password = _ask_new_password()
    _, message = user_service.update_user(sid, name=name, password=new_password, tel=tel)
    print(message)
    pause()


@cancellable
def change_role_flow():
    print_header("CHANGE USER ROLE")
    sid = ask("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        pause()
        return
    current = "Administrator" if int(user["IsAdmin"] or 0) == 1 else "Regular"
    print(f"Current role: {current}")
    new_flag = ask("New role (1 = administrator, 0 = regular user)",
                   lambda v: (v in ("0", "1"), "Enter 0 or 1."))
    if not confirm(f"Change role of {sid} to {'administrator' if new_flag == '1' else 'regular user'}?"):
        print("Change cancelled.")
        pause()
        return
    _, message = user_service.set_user_role(sid, new_flag == "1")
    print(message)
    pause()


@cancellable
def delete_user_flow():
    print_header("DELETE USER")
    sid = ask("Student ID to delete", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        pause()
        return
    if not confirm(f"Delete user {sid} ({user['Name']})? Their history will be removed."):
        print("Deletion cancelled.")
        pause()
        return
    _, message = user_service.delete_user(sid)
    print(message)
    pause()


def circulation_menu():
    actions = {
        "l": active_loans_flow,
        "o": overdue_loans_flow,
        "r": reservation_queues_flow,
        "w": admin_borrow_flow,
        "t": admin_return_flow,
        "c": admin_cancel_reservation_flow,
    }
    _run_menu("CIRCULATION MANAGEMENT", CIRCULATION_OPTIONS, actions)


@cancellable
def active_loans_flow():
    print_header("ACTIVE LOANS")
    print_table(ACTIVE_LOAN_COLUMNS, borrow_service.get_active_loans())
    pause()


@cancellable
def overdue_loans_flow():
    print_header(f"OVERDUE LOANS (more than {LOAN_PERIOD_DAYS} days)")
    print_table(ACTIVE_LOAN_COLUMNS, borrow_service.get_overdue_loans())
    pause()


@cancellable
def reservation_queues_flow():
    print_header("RESERVATION QUEUES")
    print_table(QUEUE_COLUMNS, borrow_service.get_reservation_queues())
    pause()


def _ask_student_and_book():
    sid = ask("Student ID", validator.validate_student_id)
    bid = ask("Book ID", validator.validate_book_id)
    return sid, bid


@cancellable
def admin_borrow_flow():
    print_header("BORROW ON BEHALF OF A USER")
    sid, bid = _ask_student_and_book()
    _, message = borrow_service.borrow_book(sid, bid)
    print(message)
    pause()


@cancellable
def admin_return_flow():
    print_header("RETURN ON BEHALF OF A USER")
    sid, bid = _ask_student_and_book()
    _, message = borrow_service.return_book(sid, bid)
    print(message)
    pause()


@cancellable
def admin_cancel_reservation_flow():
    print_header("CANCEL A RESERVATION")
    sid, bid = _ask_student_and_book()
    _, message = borrow_service.cancel_reservation(sid, bid)
    print(message)
    pause()


def stats_menu():
    actions = {
        "s": summary_flow,
        "f": frequency_flow,
        "c": charts_flow,
    }
    _run_menu("SYSTEM STATISTICS", STATS_OPTIONS, actions)


@cancellable
def summary_flow():
    summary = stats_service.get_summary()
    if summary is None:
        print("Statistics are unavailable right now.")
        pause()
        return
    print_header("SYSTEM STATISTICS")
    labels = [
        ("total_books", "Total books (titles)"),
        ("total_copies", "Total copies in stock"),
        ("available_copies", "Copies available to borrow"),
        ("total_users", "Total users"),
        ("active_loans", "Current loans"),
        ("reservations", "Current reservations"),
    ]
    for key, label in labels:
        print(f"  {label:<28}: {summary[key]}")
    print(f"\nLow-stock books (stock less than {LOW_STOCK_THRESHOLD}):")
    print_table(LOW_STOCK_COLUMNS, stats_service.get_low_stock_books(LOW_STOCK_THRESHOLD))
    pause()


@cancellable
def frequency_flow():
    print_header("CIRCULATION FREQUENCY (most circulated first)")
    print_table(FREQUENCY_COLUMNS, stats_service.get_circulation_frequency())
    pause()


@cancellable
def charts_flow():
    print_header("STATISTICAL CHARTS")
    removed = chart_generator.cleanup_old_charts()
    paths = stats_service.generate_charts()
    for path in paths:
        print(f"Chart saved: {path}")
    if not paths:
        print("No charts were generated (no data or a rendering error occurred).")
    print(f"Removed {removed} outdated chart file(s).")
    pause()


def _ask_optional_path(label):
    raw = ask(label, validator.validate_path, optional=True)
    return raw or None


def data_menu():
    actions = {
        "u": export_users_flow,
        "j": export_books_json_flow,
        "v": export_books_csv_flow,
        "i": import_users_flow,
        "m": import_books_flow,
    }
    _run_menu("DATA IMPORT / EXPORT", DATA_OPTIONS, actions)


@cancellable
def export_users_flow():
    path = _ask_optional_path("Output file path (blank = default folder data/export)")
    result = io_service.export_users_csv(path)
    print(f"Users exported to: {result}" if result else "Export failed. See the log file for details.")
    pause()


@cancellable
def export_books_json_flow():
    path = _ask_optional_path("Output file path (blank = default folder data/export)")
    result = io_service.export_books_json(path)
    print(f"Books exported to: {result}" if result else "Export failed. See the log file for details.")
    pause()


@cancellable
def export_books_csv_flow():
    path = _ask_optional_path("Output file path (blank = default folder data/export)")
    result = io_service.export_books_csv(path)
    print(f"Books exported to: {result}" if result else "Export failed. See the log file for details.")
    pause()


@cancellable
def import_users_flow():
    path = ask("Path of the user file (.json or .csv)", validator.validate_path)
    _, message = io_service.import_users(path)
    print(message)
    pause()


@cancellable
def import_books_flow():
    path = ask("Path of the book file (.json or .csv)", validator.validate_path)
    _, message = io_service.import_books(path)
    print(message)
    pause()


def backup_menu():
    actions = {
        "n": create_backup_flow,
        "l": list_backups_flow,
        "r": restore_flow,
    }
    _run_menu("BACKUP & RECOVERY", BACKUP_OPTIONS, actions)


@cancellable
def create_backup_flow():
    path = backup_service.backup_database()
    print(f"Backup created: {path}" if path else "Backup failed. See the log file for details.")
    pause()


@cancellable
def list_backups_flow():
    backups = backup_service.list_backups()
    if not backups:
        print("No backup files found in data/backup.")
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {os.path.basename(path)}")
    pause()


@cancellable
def restore_flow():
    backups = backup_service.list_backups()
    if not backups:
        print("No backup files found in data/backup.")
        pause()
        return
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {os.path.basename(path)}")
    choice = ask("Backup number or file name", validator.validate_path)
    if choice.isdigit() and 1 <= int(choice) <= len(backups):
        selected = backups[int(choice) - 1]
    else:
        selected = os.path.join(FILE_PATHS["backup_dir"], os.path.basename(choice))
    if not confirm("Restore the database? Current data will be replaced (a safety backup is made first)."):
        print("Restore cancelled.")
        pause()
        return
    ok = backup_service.restore_database(selected)
    print("Database restored successfully." if ok else "Restore failed: file missing, invalid or inaccessible.")
    pause()
