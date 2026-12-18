"""Multi-level command-line menus: main -> administrator/user -> management."""
import os

from config.settings import FILE_PATHS, LOW_STOCK_THRESHOLD
from config.database_mode import db_mode_manager
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.database import db_manager, describe_tables
from utils.logger import read_recent_log_lines
from utils.validators import validator
from ui.console import (
    EXIT,
    BackToPrevious,
    Menu,
    ask,
    confirm,
    pause,
    print_header,
    print_shortcut_help,
    print_table,
)


# ----- check helpers ----------------------------------------------------------
def _max_len(limit):
    return lambda v: (len(v) <= limit, f"Value must be at most {limit} characters.")


def _clearable(check):
    """Wrap a validator so that '-' is accepted as 'clear this optional field'."""
    return lambda v: (True, "") if v == "-" else check(v)


def _optional_update(raw):
    """Map prompt input to service argument: '' -> keep (None), '-' -> clear (''), else value."""
    if raw == "":
        return None
    if raw == "-":
        return ""
    return raw


def _current_sid():
    return auth_service.current_student_id()


def _print_books(rows):
    print_table(
        rows,
        ["BookId", "BookName", "Auth", "Category", "Publisher", "PublishTime",
         "NumStorage", "NumCanBorrow", "NumBookinged"],
    )


# ----- main menu & account flows ---------------------------------------------
def system_info_action():
    print_header("System Information")
    print(f"Database mode : {db_mode_manager.current_mode}")
    print(f"Database file : {db_manager.db_path}")
    print(f"Connection    : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"Auto-backup   : {'running (daily)' if backup_service.is_periodic_backup_running() else 'stopped'}")
    print("\nTable structure:")
    print(describe_tables())
    pause()


def help_action():
    help_menu().run()


def login_action():
    print_header("User Login")
    sid = ask("Student ID", validator.validate_student_id)
    password = ask("Password", validator.validate_password, secret=True)
    ok, message = auth_service.login(sid, password)
    print(f"  {message}")
    if not ok:
        pause()
        return None
    try:
        if auth_service.is_admin():
            admin_menu().run()
        else:
            user_menu().run()
    finally:
        auth_service.logout()
        print("  You have been logged out.")
    return None


def register_action():
    print_header("User Registration")
    sid = ask("Student ID (letters/digits, max 20)", validator.validate_student_id)
    name = ask("Name (1-20 characters)", validator.validate_name)
    password = ask("Password", validator.validate_password, secret=True)
    confirm_pwd = ask("Confirm password", validator.validate_password, secret=True)
    if password != confirm_pwd:
        print("  [!] Passwords do not match.")
        pause()
        return None
    tel = ask("Contact phone/email (optional)", validator.validate_tel, allow_empty=True)
    ok, message = user_service.register_user(sid, name, password, tel or None)
    print(f"  {message}")
    pause()
    return None


def main_menu_items():
    return [
        ("l", "User login", login_action),
        ("r", "User registration", register_action),
        ("i", "System information", system_info_action),
        ("h", "Help information", help_action),
        ("x", "Exit system", lambda: EXIT),
    ]


def run_main_menu():
    return Menu("LIBRARY MANAGEMENT SYSTEM - Main Menu", main_menu_items()).run()


# ----- regular user menus -----------------------------------------------------
def borrow_action():
    print_header("Borrow Book")
    bid = ask("Book ID", validator.validate_book_id)
    ok, message = borrow_service.borrow_book(_current_sid(), bid)
    print(f"  {message}")
    if not ok:
        book = book_service.get_book_by_id(bid)
        if book is not None and int(book["NumCanBorrow"] or 0) <= 0:
            if confirm("  Join the reservation queue for this book?"):
                _, reserve_msg = borrow_service.reserve_book(_current_sid(), bid)
                print(f"  {reserve_msg}")
    pause()
    return None


def return_action():
    print_header("Return Book")
    bid = ask("Book ID", validator.validate_book_id)
    _, message = borrow_service.return_book(_current_sid(), bid)
    print(f"  {message}")
    pause()
    return None


def reserve_action():
    print_header("Reserve Book (queue for out-of-stock books)")
    bid = ask("Book ID", validator.validate_book_id)
    _, message = borrow_service.reserve_book(_current_sid(), bid)
    print(f"  {message}")
    pause()
    return None


def cancel_reservation_action():
    print_header("Cancel Reservation")
    bid = ask("Book ID", validator.validate_book_id)
    if not confirm(f"Cancel your reservation for book {bid}?"):
        print("  Cancelled.")
        pause()
        return None
    _, message = borrow_service.cancel_reservation(_current_sid(), bid)
    print(f"  {message}")
    pause()
    return None


def my_history_action():
    print_header("My Circulation History")
    history = borrow_service.get_user_history(_current_sid())
    print("\n[Currently borrowed]")
    print_table(history["borrowed"], ["BookId", "BookName", "BorrowTime", "DueDate", "Overdue"])
    print("\n[Reservation queue]")
    print_table(history["reserved"], ["BookId", "BookName", "BookingState"])
    print("\n[Past records (returned)]")
    print_table(history["returned"], ["BookId", "BookName", "BorrowTime", "ReturnTime"])
    pause()
    return None


def book_status_action():
    print_header("Book Status")
    bid = ask("Book ID", validator.validate_book_id)
    status = book_service.get_book_status(bid)
    if status is None:
        print("  Book not found.")
        pause()
        return None
    book = status["book"]
    for label, key in (
        ("Book ID", "BookId"), ("Title", "BookName"), ("Author", "Auth"), ("Category", "Category"),
        ("Publisher", "Publisher"), ("Publication date", "PublishTime"), ("Stock", "NumStorage"),
        ("Available", "NumCanBorrow"), ("Reservations", "NumBookinged"),
    ):
        value = book.get(key)
        print(f"  {label:<18}: {'' if value is None else value}")
    print("\n  Current loans:")
    print_table(status["loans"], ["StudentId", "BorrowTime"])
    print("\n  Reservation queue:")
    print_table(status["reservations"], ["StudentId", "QueueNumber"])
    pause()
    return None


def _show_search(rows):
    if not rows:
        print("  No matching books found.")
    else:
        _print_books(rows)
    pause()
    return None


def search_action_title():
    kw = ask("Title keyword (partial match)", _max_len(30))
    return _show_search(book_service.search_by_title(kw))


def search_action_author():
    author = ask("Author (exact match)", _max_len(20))
    return _show_search(book_service.search_by_author(author))


def search_action_category():
    category = ask("Category (exact match)", _max_len(10))
    return _show_search(book_service.search_by_category(category))


def search_action_id():
    bid = ask("Book ID (exact match)", validator.validate_book_id)
    return _show_search(book_service.search_by_id(bid))


def search_action_publisher():
    publisher = ask("Publisher (exact match)", _max_len(30))
    return _show_search(book_service.search_by_publisher(publisher))


def search_action_all():
    return _show_search(book_service.list_all_books())


def search_menu():
    return Menu(
        "Book Search",
        [
            ("t", "Fuzzy search by title", search_action_title),
            ("a", "Search by author", search_action_author),
            ("c", "Filter by category", search_action_category),
            ("i", "Search by book ID", search_action_id),
            ("p", "Search by publisher", search_action_publisher),
            ("l", "List all books", search_action_all),
        ],
    ).run()


def user_menu():
    name = auth_service.current_user.get("Name", "") if auth_service.current_user else ""
    return Menu(
        f"Regular User Menu - {name}",
        [
            ("b", "Borrow book", borrow_action),
            ("r", "Return book", return_action),
            ("v", "Reserve book (queue)", reserve_action),
            ("s", "Search / query books", search_menu),
            ("h", "My circulation history", my_history_action),
            ("t", "Book status query", book_status_action),
            ("c", "Cancel reservation", cancel_reservation_action),
        ],
    )


# ----- administrator menus ----------------------------------------------------
def admin_menu():
    if not auth_service.is_admin():
        print("  Permission denied: administrator rights required.")
        return None
    return Menu(
        "Administrator Menu",
        [
            ("u", "User management", user_management_menu),
            ("b", "Book management", book_management_menu),
            ("c", "Circulation management", circulation_menu),
            ("s", "System statistics", statistics_menu),
            ("d", "Data export/import & backup", data_menu),
            ("f", "Regular user functions", user_menu),
        ],
    ).run()


def _ensure_admin():
    if not auth_service.is_admin():
        print("  Permission denied: administrator rights required.")
        pause()
        return False
    return True


def list_users_action():
    if not _ensure_admin():
        return None
    users = user_service.get_all_users()
    for user in users:
        user["Role"] = "admin" if int(user.get("IsAdmin") or 0) == 1 else "user"
    print_table(users, ["StudentId", "Name", "Role", "tel", "CreateTime"])
    pause()
    return None


def view_user_action():
    if not _ensure_admin():
        return None
    sid = ask("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
    else:
        print(f"  Student ID : {user['StudentId']}")
        print(f"  Name       : {user['Name']}")
        print(f"  Role       : {'administrator' if int(user['IsAdmin'] or 0) == 1 else 'regular user'}")
        print(f"  Contact    : {user['tel'] or ''}")
        print(f"  Created    : {user['CreateTime']}")
        history = borrow_service.get_user_history(sid)
        print(f"  Borrowed now: {len(history['borrowed'])}, reservations: {len(history['reserved'])}")
    pause()
    return None


def register_user_action():
    if not _ensure_admin():
        return None
    return register_action()


def edit_user_action():
    if not _ensure_admin():
        return None
    sid = ask("Student ID of user to edit", validator.validate_student_id)
    if user_service.get_user_by_id(sid) is None:
        print("  User not found.")
        pause()
        return None
    name = ask("New name (blank = keep)", _clearable(validator.validate_name), allow_empty=True)
    password = ask("New password (blank = keep)", validator.validate_password, allow_empty=True, secret=True)
    tel = ask("New contact (blank = keep, '-' = clear)", _clearable(validator.validate_tel), allow_empty=True)
    ok, message = user_service.update_user(
        sid,
        name=name if name else None,
        password=password if password else None,
        tel=_optional_update(tel),
    )
    print(f"  {message}")
    pause()
    return None


def set_role_action():
    if not _ensure_admin():
        return None
    sid = ask("Student ID", validator.validate_student_id)
    choice = ask("New role (1 = regular user, 2 = administrator)", lambda v: (v in ("1", "2"), "Enter 1 or 2."))
    if sid == _current_sid() and choice == "1":
        print("  [!] You cannot remove your own administrator rights.")
        pause()
        return None
    ok, message = user_service.set_user_role(sid, choice == "2")
    print(f"  {message}")
    pause()
    return None


def delete_user_action():
    if not _ensure_admin():
        return None
    sid = ask("Student ID to delete", validator.validate_student_id)
    if sid == _current_sid():
        print("  [!] You cannot delete the account you are logged in with.")
        pause()
        return None
    if user_service.get_user_by_id(sid) is None:
        print("  User not found.")
        pause()
        return None
    if not confirm(f"Permanently delete user '{sid}' and all related records?"):
        print("  Deletion cancelled.")
        pause()
        return None
    _, message = user_service.delete_user(sid)
    print(f"  {message}")
    pause()
    return None


def user_management_menu():
    if not _ensure_admin():
        return None
    return Menu(
        "User Management",
        [
            ("l", "List all users", list_users_action),
            ("v", "View user details", view_user_action),
            ("r", "Register new user", register_user_action),
            ("e", "Edit user information", edit_user_action),
            ("p", "Set user permission level", set_role_action),
            ("d", "Delete user", delete_user_action),
        ],
    ).run()


def add_book_action():
    if not _ensure_admin():
        return None
    print_header("Add Book")
    title = ask("Title (1-30 characters)", validator.validate_book_name)
    bid = ask("Book ID (letters/digits/hyphen, max 30)", validator.validate_book_id)
    if book_service.get_book_by_id(bid) is not None:
        print(f"  [!] Book ID '{bid}' already exists.")
        pause()
        return None
    author = ask("Author (1-20 characters)", validator.validate_author)
    category = ask("Category (optional, max 10)", validator.validate_category, allow_empty=True)
    publisher = ask("Publisher (optional, max 30)", validator.validate_publisher, allow_empty=True)
    publish_time = ask("Publication date YYYY-MM-DD (optional)", validator.validate_date, allow_empty=True)
    stock = ask("Stock quantity (non-negative integer)", validator.validate_non_negative_int)
    ok, message = book_service.add_book(
        title, bid, author, category or None, publisher or None, publish_time or None, int(stock)
    )
    print(f"  {message}")
    pause()
    return None


def edit_book_action():
    if not _ensure_admin():
        return None
    print_header("Edit Book (blank = keep, '-' = clear optional field)")
    bid = ask("Book ID", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  Book not found.")
        pause()
        return None
    print(f"  Current: {book['BookName']} | {book['Auth']} | stock {book['NumStorage']} "
          f"| available {book['NumCanBorrow']}")
    title = ask("New title", _clearable(validator.validate_book_name), allow_empty=True)
    author = ask("New author", validator.validate_author, allow_empty=True)
    category = ask("New category", _clearable(validator.validate_category), allow_empty=True)
    publisher = ask("New publisher", _clearable(validator.validate_publisher), allow_empty=True)
    publish_time = ask("New publication date", _clearable(validator.validate_publish_time), allow_empty=True)
    stock = ask("New stock quantity", validator.validate_non_negative_int, allow_empty=True)
    ok, message = book_service.update_book(
        bid,
        book_name=title if title else None,
        auth=author if author else None,
        category=_optional_update(category),
        publisher=_optional_update(publisher),
        publish_time=_optional_update(publish_time),
        num_storage=stock if stock else None,
    )
    print(f"  {message}")
    pause()
    return None


def delete_book_action():
    if not _ensure_admin():
        return None
    bid = ask("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  Book not found.")
        pause()
        return None
    if not confirm(f"Delete '{book['BookName']}' ({bid}) and its circulation records?"):
        print("  Deletion cancelled.")
        pause()
        return None
    _, message = book_service.delete_book(bid)
    print(f"  {message}")
    pause()
    return None


def list_books_admin_action():
    if not _ensure_admin():
        return None
    _print_books(book_service.list_all_books())
    pause()
    return None


def book_management_menu():
    if not _ensure_admin():
        return None
    return Menu(
        "Book Management",
        [
            ("a", "Add book", add_book_action),
            ("e", "Edit book", edit_book_action),
            ("d", "Delete book", delete_book_action),
            ("s", "Search books", search_menu),
            ("l", "List all books", list_books_admin_action),
            ("t", "Book status query", book_status_action),
        ],
    ).run()


def active_loans_action():
    if not _ensure_admin():
        return None
    print_table(borrow_service.get_all_active_loans(), ["StudentId", "BookId", "BookName", "BorrowTime", "DueDate", "Overdue"])
    pause()
    return None


def overdue_loans_action():
    if not _ensure_admin():
        return None
    overdue = [loan for loan in borrow_service.get_all_active_loans() if loan.get("Overdue")]
    print_table(overdue, ["StudentId", "BookId", "BookName", "BorrowTime", "DueDate"])
    pause()
    return None


def reservations_action():
    if not _ensure_admin():
        return None
    print_table(borrow_service.get_all_reservations(), ["BookId", "BookName", "StudentId", "QueueNumber"])
    pause()
    return None


def borrow_for_student_action():
    if not _ensure_admin():
        return None
    sid = ask("Student ID", validator.validate_student_id)
    bid = ask("Book ID", validator.validate_book_id)
    _, message = borrow_service.borrow_book(sid, bid)
    print(f"  {message}")
    pause()
    return None


def return_for_student_action():
    if not _ensure_admin():
        return None
    sid = ask("Student ID", validator.validate_student_id)
    bid = ask("Book ID", validator.validate_book_id)
    _, message = borrow_service.return_book(sid, bid)
    print(f"  {message}")
    pause()
    return None


def circulation_menu():
    if not _ensure_admin():
        return None
    return Menu(
        "Circulation Management",
        [
            ("l", "Active loans", active_loans_action),
            ("o", "Overdue loans", overdue_loans_action),
            ("p", "Pending reservations", reservations_action),
            ("b", "Borrow on behalf of a student", borrow_for_student_action),
            ("t", "Return on behalf of a student", return_for_student_action),
        ],
    ).run()


def show_statistics_action():
    if not _ensure_admin():
        return None
    stats = stats_service.get_system_stats()
    print_header("System Statistics")
    print(f"  Total book titles : {stats['total_books']}")
    print(f"  Total copies      : {stats['total_copies']}")
    print(f"  Total users       : {stats['total_users']}")
    print(f"  Current loans     : {stats['active_loans']} (overdue: {stats['overdue_loans']})")
    print(f"  Current reservations: {stats['active_reservations']}")
    print(f"\n  Books with insufficient stock (fewer than {LOW_STOCK_THRESHOLD} copies):")
    print_table(stats["low_stock"], ["BookId", "BookName", "NumStorage"])
    print("\n  Circulation frequency (most circulated first):")
    print_table(stats["circulation"], ["BookId", "BookName", "times"])
    pause()
    return None


def generate_charts_action():
    if not _ensure_admin():
        return None
    bar = chart_generator.generate_circulation_bar_chart()
    pie = chart_generator.generate_category_pie_chart()
    print_header("Chart Generation")
    print(f"  Circulation bar chart: {bar or 'not generated (no data or error, see logs)'}")
    print(f"  Category pie chart   : {pie or 'not generated (no data or error, see logs)'}")
    removed = chart_generator.cleanup_old_charts(max_age_days=30)
    print(f"  Old charts cleaned up: {removed}")
    pause()
    return None


def statistics_menu():
    if not _ensure_admin():
        return None
    return Menu(
        "System Statistics",
        [
            ("s", "Show statistics", show_statistics_action),
            ("c", "Generate charts (PNG)", generate_charts_action),
        ],
    ).run()


def export_users_action():
    if not _ensure_admin():
        return None
    default = os.path.join(FILE_PATHS["export_dir"], "users_export.csv")
    path = ask(f"Output CSV path (blank = {default})", _max_len(260), allow_empty=True) or default
    _, message = data_io_service.export_users_csv(path)
    print(f"  {message}")
    pause()
    return None


def export_books_action():
    if not _ensure_admin():
        return None
    default = os.path.join(FILE_PATHS["export_dir"], "books_export.json")
    path = ask(f"Output JSON path (blank = {default})", _max_len(260), allow_empty=True) or default
    _, message = data_io_service.export_books_json(path)
    print(f"  {message}")
    pause()
    return None


def import_users_action():
    if not _ensure_admin():
        return None
    path = ask("Path to user data file (.json or .csv)", _max_len(260))
    _, message = data_io_service.import_users_file(path)
    print(f"  {message}")
    pause()
    return None


def import_books_action():
    if not _ensure_admin():
        return None
    path = ask("Path to book data file (.json or .csv)", _max_len(260))
    _, message = data_io_service.import_books_file(path)
    print(f"  {message}")
    pause()
    return None


def backup_now_action():
    if not _ensure_admin():
        return None
    ok, message = backup_service.backup_database()
    print(f"  {'Backup created: ' if ok else ''}{message}")
    pause()
    return None


def restore_action():
    if not _ensure_admin():
        return None
    backups = backup_service.list_backups()
    if backups:
        print("  Available backups:")
        for item in backups:
            print(f"    {item}")
    else:
        print("  No backups found in data/backup.")
    path = ask("Backup file path to restore", _max_len(260))
    if not confirm("Restoring overwrites current data. Continue?"):
        print("  Restore cancelled.")
        pause()
        return None
    _, message = backup_service.restore_database(path)
    print(f"  {message}")
    pause()
    return None


def backup_status_action():
    if not _ensure_admin():
        return None
    running = "running (every 24 hours)" if backup_service.is_periodic_backup_running() else "stopped"
    print(f"  Automatic backup: {running}")
    print(f"  Last backup     : {backup_service.last_backup or 'none in this session'}")
    pause()
    return None


def view_log_action():
    if not _ensure_admin():
        return None
    lines = read_recent_log_lines(30)
    if lines is None:
        print("  Log file is not available (missing or permission denied).")
    else:
        for line in lines:
            print("  " + line)
    pause()
    return None


def data_menu():
    if not _ensure_admin():
        return None
    return Menu(
        "Data Export/Import & Backup",
        [
            ("u", "Export user data (CSV)", export_users_action),
            ("b", "Export book data (JSON)", export_books_action),
            ("i", "Import user data (JSON/CSV)", import_users_action),
            ("k", "Import book data (JSON/CSV)", import_books_action),
            ("c", "Backup database now", backup_now_action),
            ("r", "Restore database from backup", restore_action),
            ("a", "Automatic backup status", backup_status_action),
            ("l", "View recent system log", view_log_action),
        ],
    ).run()


# ----- help -------------------------------------------------------------------
def help_input_formats():
    print_header("Input Formats")
    print("  Student ID : letters and digits only, 1-20 characters, no special characters.")
    print("  Name       : 1-20 characters; Chinese or English letters, spaces, . - '")
    print("  Password   : non-empty, up to 64 characters (stored as MD5 hash).")
    print("  Contact    : optional, up to 30 characters (phone number or e-mail).")
    print("  Book ID    : letters, digits and hyphens, 1-30 characters (ISBN recommended).")
    print("  Title      : 1-30 characters. Author: 1-20. Category: 1-10. Publisher: 1-30.")
    print("  Date       : YYYY-MM-DD, e.g. 2024-01-31.")
    print("  Quantity   : non-negative integer.")
    print("  Data files : JSON (list of records or {\"books\": [...]} / {\"users\": [...]}) or CSV with headers.")
    pause()
    return None


def help_functions():
    print_header("Function Descriptions")
    print("  Regular users: borrow (max 5 books, 30-day loan), return, reserve out-of-stock")
    print("                 books (queue), search books, view history, query book status.")
    print("  Administrators: user management, book management (add/edit/delete with confirmation),")
    print("                 circulation management, system statistics and charts, data import/")
    print("                 export, backup/restore and system log viewing.")
    print("  Returns automatically assign the copy to the first eligible reservation in the queue.")
    print("  Default administrator account is 'admin'; change its password after first login.")
    pause()
    return None


def help_shortcuts():
    print_header("Shortcut Keys")
    print_shortcut_help()
    print("  Main menu: l login, r register, i system info, h help, x exit.")
    print("  Admin menu: u users, b books, c circulation, s statistics, d data, f user functions.")
    pause()
    return None


def help_menu():
    return Menu(
        "Help Information",
        [
            ("i", "Input format instructions", help_input_formats),
            ("f", "Function descriptions", help_functions),
            ("k", "Shortcut key prompts", help_shortcuts),
        ],
    )
