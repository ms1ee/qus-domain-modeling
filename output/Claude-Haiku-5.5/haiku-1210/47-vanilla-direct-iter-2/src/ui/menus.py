"""Multi-level command menus and interaction flows."""
import getpass

from config.database_mode import db_mode_manager
from config.settings import BUSINESS_RULES, FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_service import data_service, periodic_backup_scheduler
from services.statistics_service import statistics_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.database import db_manager
from utils.validators import validator
from ui.console import (
    CANCEL_TOKEN,
    Menu,
    MenuItem,
    ask,
    ask_password,
    ask_valid,
    confirm,
    pause,
    print_error,
    print_info,
    print_success,
    print_table,
    print_title,
    read_line,
)
from ui.help_center import ADMIN_HELP, MAIN_HELP, USER_HELP, show_help_menu

BOOK_COLUMNS = ["BookId", "BookName", "Auth", "Category", "Publisher", "PublishTime",
                "NumStorage", "NumCanBorrow", "NumBookinged"]
BOOK_HEADERS = ["Book ID", "Title", "Author", "Category", "Publisher", "Published",
                "Stock", "Available", "Reserved"]
USER_COLUMNS = ["StudentId", "Name", "Role", "tel", "CreateTime"]
USER_HEADERS = ["Student ID", "Name", "Role", "Contact", "Created"]


# ----- helpers --------------------------------------------------------------
def _require_login():
    if auth_service.is_logged_in():
        return True
    print_error("Authentication required. Please log in first.")
    pause()
    return False


def _require_admin():
    if auth_service.is_admin():
        return True
    print_error("Administrator privileges are required for this function.")
    pause()
    return False


def _current_id():
    return auth_service.current_user["StudentId"] if auth_service.current_user else None


def _show_result(ok, message):
    if ok:
        print_success(message)
    else:
        print_error(message)
    pause()


def _user_rows(rows):
    result = []
    for row in rows:
        item = dict(row)
        item["Role"] = "Administrator" if int(item.get("IsAdmin") or 0) == 1 else "Regular"
        result.append(item)
    return result


def _submenu(builder, admin_only=False):
    def open_menu():
        if admin_only and not _require_admin():
            return None
        return builder().run()
    return open_menu


# ----- main menu, login and registration ------------------------------------
def run_main_menu():
    menu = Menu(
        "LIBRARY MANAGEMENT SYSTEM - MAIN MENU",
        [
            MenuItem("1", "l", "User login", login_flow),
            MenuItem("2", "r", "User registration", register_flow),
            MenuItem("3", "i", "System information", system_information),
            MenuItem("4", "h", "Help information", show_help_menu),
            MenuItem("0", "x", "Exit system", lambda: "exit"),
        ],
        help_text=MAIN_HELP,
    )
    return menu.run()


def login_flow():
    print_title("USER LOGIN")
    sid = ask("Student ID (/cancel to abort): ")
    if sid is None:
        return None
    password = getpass.getpass("Password: ")
    ok, message = auth_service.login(sid, password)
    if not ok:
        print_error(message)
        pause()
        return None
    print_success(message)
    if auth_service.is_admin():
        build_admin_menu().run()
    else:
        build_user_menu().run()
    return None


def register_flow():
    print_title("USER REGISTRATION")
    print("Enter the four required items. Type /cancel at any prompt to abort.")
    sid = ask_valid("Student ID (1-20 letters/digits): ", validator.validate_student_id)
    if sid is None:
        return None
    name = ask_valid("Name (1-20 characters): ", validator.validate_name)
    if name is None:
        return None
    password = ask_password("Password (6-32 characters, no spaces): ", validator.validate_password)
    if password is None:
        return None
    tel = ask_valid("Contact phone/email (optional, Enter to skip): ", validator.validate_tel, optional=True)
    if tel is None:
        return None
    ok, message = user_service.register_user(sid, name, password, tel or None)
    _show_result(ok, message)
    return None


def system_information():
    print_title("SYSTEM INFORMATION")
    print(f"Database mode    : {db_mode_manager.current_mode}")
    print(f"Database file    : {db_manager.db_path}")
    print(f"Connection       : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"Log file         : {FILE_PATHS['log_file']}")
    print(f"Charts folder    : {FILE_PATHS['charts_dir']}")
    print(f"Backup folder    : {FILE_PATHS['backup_dir']}")
    print(f"Loan period      : {BUSINESS_RULES['loan_period_days']} days")
    print(f"Borrow limits    : regular {BUSINESS_RULES['max_borrow_regular']}, "
          f"administrator {BUSINESS_RULES['max_borrow_admin']}")
    print(f"Logged in as     : {_current_id() or 'nobody'}")
    pause()
    return None


def _logout():
    auth_service.logout()
    print_info("You have logged out.")
    return "logout"


# ----- menus -----------------------------------------------------------------
def build_user_menu(allow_logout=True):
    items = [
        MenuItem("1", "b", "Borrow a book", lambda: _circulation_action(borrow_service.borrow_book, "BORROW A BOOK")),
        MenuItem("2", "r", "Return a book", lambda: _circulation_action(borrow_service.return_book, "RETURN A BOOK")),
        MenuItem("3", "v", "Reserve a book (queue)", lambda: _circulation_action(borrow_service.reserve_book, "RESERVE A BOOK")),
        MenuItem("4", "s", "Search books", search_flow),
        MenuItem("5", "t", "Book status", book_status_flow),
        MenuItem("6", "m", "My circulation history", history_flow),
        MenuItem("7", "w", "Cancel my reservation", lambda: _circulation_action(borrow_service.cancel_reservation, "CANCEL RESERVATION")),
    ]
    if allow_logout:
        items.append(MenuItem("0", "o", "Logout", _logout))
        title = f"REGULAR USER MENU - {auth_service.current_user['Name'] if auth_service.current_user else ''}"
    else:
        items.append(MenuItem("0", "b", "Back to administrator menu", lambda: None))
        title = "REGULAR USER FUNCTIONS"
    return Menu(title, items, help_text=USER_HELP)


def build_admin_menu():
    return Menu(
        "ADMINISTRATOR MENU",
        [
            MenuItem("1", "u", "User management", _submenu(build_user_management, True)),
            MenuItem("2", "k", "Book management", _submenu(build_book_management, True)),
            MenuItem("3", "c", "Circulation management", _submenu(build_circulation_menu, True)),
            MenuItem("4", "s", "System statistics", _submenu(build_statistics_menu, True)),
            MenuItem("5", "d", "Data management (import/export/backup)", _submenu(build_data_menu, True)),
            MenuItem("6", "p", "Regular user functions", lambda: build_user_menu(False).run() if _require_admin() else None),
            MenuItem("0", "o", "Logout", _logout),
        ],
        help_text=ADMIN_HELP,
    )


def build_user_management():
    return Menu(
        "USER MANAGEMENT",
        [
            MenuItem("1", "a", "Add user", admin_add_user_flow),
            MenuItem("2", "l", "List users", list_users_view),
            MenuItem("3", "v", "View user", view_user_flow),
            MenuItem("4", "m", "Modify user", modify_user_flow),
            MenuItem("5", "p", "Change user permission", permission_flow),
            MenuItem("6", "x", "Delete user", delete_user_flow),
        ],
    )


def build_book_management():
    return Menu(
        "BOOK MANAGEMENT",
        [
            MenuItem("1", "a", "Add book", add_book_flow),
            MenuItem("2", "m", "Modify book", modify_book_flow),
            MenuItem("3", "x", "Delete book", delete_book_flow),
            MenuItem("4", "s", "Search books", search_flow),
            MenuItem("5", "v", "Book status", book_status_flow),
            MenuItem("6", "i", "Batch import books (JSON/CSV)", import_books_flow),
            MenuItem("7", "e", "Export books (JSON)", export_books_flow),
        ],
    )


def build_circulation_menu():
    return Menu(
        "CIRCULATION MANAGEMENT",
        [
            MenuItem("1", "l", "List active loans", active_loans_view),
            MenuItem("2", "o", "Overdue loans", overdue_loans_view),
            MenuItem("3", "q", "Reservation queues", reservation_queue_view),
            MenuItem("4", "b", "Borrow on behalf of a user", lambda: _circulation_action(borrow_service.borrow_book, "BORROW ON BEHALF", True)),
            MenuItem("5", "f", "Return on behalf of a user", lambda: _circulation_action(borrow_service.return_book, "RETURN ON BEHALF", True)),
            MenuItem("6", "x", "Cancel a user's reservation", lambda: _circulation_action(borrow_service.cancel_reservation, "CANCEL RESERVATION", True)),
        ],
    )


def build_statistics_menu():
    return Menu(
        "SYSTEM STATISTICS",
        [
            MenuItem("1", "o", "Overview (totals, loans, low stock)", overview_view),
            MenuItem("2", "f", "Circulation frequency ranking", frequency_view),
            MenuItem("3", "c", "Generate statistical charts (PNG)", charts_view),
        ],
    )


def build_data_menu():
    return Menu(
        "DATA MANAGEMENT",
        [
            MenuItem("1", "u", "Export users (CSV)", export_users_flow),
            MenuItem("2", "b", "Export books (JSON)", export_books_flow),
            MenuItem("3", "i", "Import users (JSON/CSV)", import_users_flow),
            MenuItem("4", "j", "Import books (JSON/CSV)", import_books_flow),
            MenuItem("5", "k", "Backup database now", backup_flow),
            MenuItem("6", "r", "Restore database from backup", restore_flow),
            MenuItem("7", "l", "List backups", list_backups_view),
            MenuItem("8", "g", "Clean up old chart files", cleanup_charts_flow),
        ],
    )


# ----- user management -------------------------------------------------------
def admin_add_user_flow():
    if not _require_admin():
        return None
    print_title("ADD USER")
    sid = ask_valid("Student ID (1-20 letters/digits): ", validator.validate_student_id)
    if sid is None:
        return None
    name = ask_valid("Name (1-20 characters): ", validator.validate_name)
    if name is None:
        return None
    password = ask_password("Password (6-32 characters): ", validator.validate_password)
    if password is None:
        return None
    tel = ask_valid("Contact (optional): ", validator.validate_tel, optional=True)
    if tel is None:
        return None
    admin_answer = read_line("Grant administrator privilege? (y/N): ").lower()
    ok, message = user_service.add_user(
        sid, name, password, tel or None, admin_answer in ("y", "yes"), operator=_current_id()
    )
    _show_result(ok, message)
    return None


def list_users_view():
    if not _require_admin():
        return None
    print_table(_user_rows(user_service.get_all_users()), USER_COLUMNS, USER_HEADERS)
    pause()
    return None


def _ask_existing_user(prompt="Student ID: "):
    sid = ask_valid(prompt, validator.validate_student_id)
    if sid is None:
        return None
    user = user_service.get_user_by_id(sid)
    if not user:
        print_error(f"No user found with student ID '{sid}'.")
        pause()
        return None
    return user


def view_user_flow():
    if not _require_admin():
        return None
    user = _ask_existing_user()
    if user:
        print_table(_user_rows([user]), USER_COLUMNS, USER_HEADERS)
        pause()
    return None


def modify_user_flow():
    if not _require_admin():
        return None
    user = _ask_existing_user()
    if not user:
        return None
    print_table(_user_rows([user]), USER_COLUMNS, USER_HEADERS)
    print("  [1] Name   [2] Password   [3] Contact")
    choice = read_line("Field to change (Enter to cancel): ")
    if choice == "1":
        value = ask_valid("New name: ", validator.validate_name)
        if value is None:
            return None
        ok, message = user_service.update_user(user["StudentId"], name=value)
    elif choice == "2":
        value = ask_password("New password: ", validator.validate_password)
        if value is None:
            return None
        ok, message = user_service.update_user(user["StudentId"], password=value)
    elif choice == "3":
        value = ask_valid("New contact (empty to clear): ", validator.validate_tel, optional=True)
        if value is None:
            return None
        ok, message = user_service.update_user(user["StudentId"], tel=value)
    else:
        return None
    _show_result(ok, message)
    return None


def permission_flow():
    if not _require_admin():
        return None
    user = _ask_existing_user()
    if not user:
        return None
    print_table(_user_rows([user]), USER_COLUMNS, USER_HEADERS)
    answer = read_line("Set role: [A] Administrator  [R] Regular user (Enter to cancel): ").lower()
    if answer not in ("a", "r"):
        return None
    ok, message = user_service.set_permission(user["StudentId"], answer == "a", operator_id=_current_id())
    _show_result(ok, message)
    return None


def delete_user_flow():
    if not _require_admin():
        return None
    user = _ask_existing_user()
    if not user:
        return None
    print_table(_user_rows([user]), USER_COLUMNS, USER_HEADERS)
    if not confirm(f"Delete user '{user['Name']}' ({user['StudentId']})?"):
        print_info("Deletion cancelled.")
        pause()
        return None
    ok, message = user_service.delete_user(user["StudentId"], operator_id=_current_id())
    _show_result(ok, message)
    return None


# ----- book management -------------------------------------------------------
def add_book_flow():
    if not _require_admin():
        return None
    print_title("ADD BOOK")
    title = ask_valid("Title (1-30 characters): ", validator.validate_book_name)
    if title is None:
        return None
    book_id = ask_valid("Book ID (letters/digits/hyphens, ISBN recommended): ", validator.validate_book_id)
    if book_id is None:
        return None
    if book_service.get_book_by_id(book_id):
        print_error(f"Book ID '{book_id}' already exists.")
        pause()
        return None
    author = ask_valid("Author (1-20 characters): ", validator.validate_author)
    if author is None:
        return None
    category = ask_valid("Category (optional, 1-10 characters): ", validator.validate_category, optional=True)
    if category is None:
        return None
    publisher = ask_valid("Publisher (optional, 1-30 characters): ", validator.validate_publisher, optional=True)
    if publisher is None:
        return None
    publish_time = ask_valid("Publication date (YYYY-MM-DD, optional): ", validator.validate_optional_date, optional=True)
    if publish_time is None:
        return None
    stock = ask_valid("Stock quantity (non-negative integer): ", validator.validate_stock)
    if stock is None:
        return None
    ok, message = book_service.add_book(
        title, book_id, author, category or None, publisher or None, publish_time or None, int(stock)
    )
    _show_result(ok, message)
    return None


BOOK_FIELD_OPTIONS = [
    ("1", "Title", "book_name", validator.validate_book_name, False),
    ("2", "Author", "auth", validator.validate_author, False),
    ("3", "Category", "category", validator.validate_category, True),
    ("4", "Publisher", "publisher", validator.validate_publisher, True),
    ("5", "Publication date", "publish_time", validator.validate_optional_date, True),
    ("6", "Stock quantity", "num_storage", validator.validate_stock, False),
]


def modify_book_flow():
    if not _require_admin():
        return None
    book_id = ask("Book ID to modify (/cancel to abort): ")
    if book_id is None:
        return None
    book = book_service.get_book_by_id(book_id)
    if not book:
        print_error(f"Book ID '{book_id}' does not exist.")
        pause()
        return None
    print_table([book], BOOK_COLUMNS, BOOK_HEADERS)
    for number, label, _key, _validator, _optional in BOOK_FIELD_OPTIONS:
        print(f"  [{number}] {label}")
    choice = read_line("Field number to change (Enter to cancel): ")
    selected = next((option for option in BOOK_FIELD_OPTIONS if option[0] == choice), None)
    if selected is None:
        return None
    _number, label, key, check, optional = selected
    value = ask_valid(f"New {label}{' (empty to clear)' if optional else ''}: ", check, optional=optional)
    if value is None:
        return None
    ok, message = book_service.update_book(book["BookId"], **{key: value})
    _show_result(ok, message)
    return None


def delete_book_flow():
    if not _require_admin():
        return None
    book_id = ask("Book ID to delete (/cancel to abort): ")
    if book_id is None:
        return None
    book = book_service.get_book_by_id(book_id)
    if not book:
        print_error(f"Book ID '{book_id}' does not exist.")
        pause()
        return None
    print_table([book], BOOK_COLUMNS, BOOK_HEADERS)
    if not confirm(f"Delete book '{book['BookName']}' ({book['BookId']})?"):
        print_info("Deletion cancelled.")
        pause()
        return None
    ok, message = book_service.delete_book(book["BookId"])
    _show_result(ok, message)
    return None


def search_flow():
    print_title("SEARCH BOOKS")
    print("  [1] Title (fuzzy)   [2] Author (exact)   [3] Category (exact)")
    print("  [4] Book ID (exact) [5] Publisher (exact) [6] List all books")
    choice = read_line("Select search type: ")
    searches = {
        "1": ("Title keyword: ", book_service.search_by_title),
        "2": ("Author name: ", book_service.search_by_author),
        "3": ("Category: ", book_service.search_by_category),
        "4": ("Book ID: ", book_service.search_by_book_id),
        "5": ("Publisher: ", book_service.search_by_publisher),
        "6": (None, None),
    }
    if choice not in searches:
        print_error("Unknown search type.")
        pause()
        return None
    prompt, func = searches[choice]
    if func is None:
        results = book_service.get_all_books()
    else:
        keyword = ask(prompt)
        if keyword is None:
            return None
        results = func(keyword)
    print(f"{len(results)} book(s) found.")
    print_table(results, BOOK_COLUMNS, BOOK_HEADERS)
    pause()
    return None


def book_status_flow():
    book_id = ask("Book ID (/cancel to abort): ")
    if book_id is None:
        return None
    status = borrow_service.get_book_status(book_id)
    if status is None:
        print_error(f"Book ID '{book_id}' does not exist.")
        pause()
        return None
    print_title("BOOK STATUS")
    print_table([status["book"]], BOOK_COLUMNS, BOOK_HEADERS)
    print("\nCurrent loans:")
    print_table(status["loans"], ["StudentId", "BorrowTime"], ["Student ID", "Borrowed on"])
    print("\nReservation queue:")
    print_table(status["queue"], ["QueuePosition", "StudentId"], ["Position", "Student ID"])
    pause()
    return None


def import_books_flow():
    if not _require_admin():
        return None
    path = ask("Path to book file (JSON or CSV, /cancel to abort): ")
    if path is None:
        return None
    ok, message = data_service.import_books(path)
    _show_result(ok, message)
    return None


def export_books_flow():
    if not _require_admin():
        return None
    target = data_service.export_books_json()
    if target:
        _show_result(True, f"Books exported to {target}")
    else:
        _show_result(False, "Book export failed. Check file permissions and the logs.")
    return None


# ----- circulation -----------------------------------------------------------
def _circulation_action(action, title, admin_mode=False):
    if not _require_login():
        return None
    if admin_mode and not _require_admin():
        return None
    print_title(title)
    student = _current_id()
    if admin_mode:
        student = ask_valid("Target student ID: ", validator.validate_student_id)
        if student is None:
            return None
    elif not auth_service.is_admin():
        student = _current_id()
    book_id = ask_valid("Book ID (/cancel to abort): ", validator.validate_book_id)
    if book_id is None:
        return None
    ok, message = action(student, book_id)
    _show_result(ok, message)
    return None


def history_flow():
    if not _require_login():
        return None
    data = borrow_service.get_user_circulation(_current_id())
    print_title("MY CIRCULATION HISTORY")
    print("Currently borrowed:")
    print_table(data["borrowed"], ["BookId", "BookName", "BorrowTime", "DueDate", "Overdue"],
                ["Book ID", "Title", "Borrowed", "Due", "Overdue"])
    print("\nReservations:")
    print_table(data["reserved"], ["BookId", "BookName", "QueuePosition"],
                ["Book ID", "Title", "Queue position"])
    print("\nPast returns:")
    print_table(data["returned"], ["BookId", "BookName", "BorrowTime", "ReturnTime"],
                ["Book ID", "Title", "Borrowed", "Returned"])
    pause()
    return None


def active_loans_view():
    if not _require_admin():
        return None
    print_title("ACTIVE LOANS")
    print_table(borrow_service.get_active_loans(),
                ["StudentId", "BookId", "BookName", "BorrowTime", "DueDate", "Overdue"],
                ["Student ID", "Book ID", "Title", "Borrowed", "Due", "Overdue"])
    pause()
    return None


def overdue_loans_view():
    if not _require_admin():
        return None
    print_title("OVERDUE LOANS")
    print_table(borrow_service.get_overdue_loans(),
                ["StudentId", "BookId", "BookName", "BorrowTime", "DueDate"],
                ["Student ID", "Book ID", "Title", "Borrowed", "Due"])
    pause()
    return None


def reservation_queue_view():
    if not _require_admin():
        return None
    print_title("RESERVATION QUEUES")
    print_table(borrow_service.get_reservation_queue(),
                ["BookId", "BookName", "QueuePosition", "StudentId"],
                ["Book ID", "Title", "Position", "Student ID"])
    pause()
    return None


# ----- statistics ------------------------------------------------------------
def overview_view():
    if not _require_admin():
        return None
    overview = statistics_service.get_overview()
    print_title("SYSTEM OVERVIEW")
    print(f"Total books          : {overview['total_books']}")
    print(f"Total users          : {overview['total_users']}")
    print(f"Total copies         : {overview['total_copies']}")
    print(f"Current loans        : {overview['active_loans']}")
    print(f"Overdue loans        : {overview['overdue_loans']}")
    print(f"Current reservations : {overview['active_reservations']}")
    print(f"\nBooks with low stock (fewer than {BUSINESS_RULES['low_stock_threshold']} copies):")
    print_table(overview["low_stock"], ["BookId", "BookName", "NumStorage"],
                ["Book ID", "Title", "Current stock"])
    pause()
    return None


def frequency_view():
    if not _require_admin():
        return None
    print_title("CIRCULATION FREQUENCY")
    print_table(statistics_service.get_circulation_frequency(),
                ["BookId", "BookName", "Frequency"], ["Book ID", "Title", "Times circulated"])
    pause()
    return None


def charts_view():
    if not _require_admin():
        return None
    paths = chart_generator.generate_all_charts()
    if not paths:
        print_error("No chart could be generated (no data or matplotlib unavailable).")
    for path in paths:
        print_success(f"Chart saved: {path}")
    pause()
    return None


# ----- data management -------------------------------------------------------
def export_users_flow():
    if not _require_admin():
        return None
    target = data_service.export_users_csv()
    if target:
        _show_result(True, f"Users exported to {target} (password hashes are not exported).")
    else:
        _show_result(False, "User export failed. Check file permissions and the logs.")
    return None


def import_users_flow():
    if not _require_admin():
        return None
    path = ask("Path to user file (JSON or CSV, /cancel to abort): ")
    if path is None:
        return None
    ok, message = data_service.import_users(path)
    _show_result(ok, message)
    return None


def backup_flow():
    if not _require_admin():
        return None
    target = data_service.backup_database()
    if target:
        _show_result(True, f"Backup created: {target}")
    else:
        _show_result(False, "Backup failed. Check the logs and folder permissions.")
    return None


def list_backups_view():
    if not _require_admin():
        return None
    backups = data_service.list_backups()
    print_title("AVAILABLE BACKUPS")
    if not backups:
        print("(no backups found)")
    for index, path in enumerate(backups, start=1):
        print(f"  [{index}] {path}")
    pause()
    return None


def restore_flow():
    if not _require_admin():
        return None
    backups = data_service.list_backups()
    print_title("RESTORE DATABASE")
    for index, path in enumerate(backups, start=1):
        print(f"  [{index}] {path}")
    selection = ask("Backup number or full file path (/cancel to abort): ")
    if selection is None:
        return None
    if selection.isdigit() and 1 <= int(selection) <= len(backups):
        path = backups[int(selection) - 1]
    else:
        path = selection
    if not confirm("Restoring replaces the current database (a safety backup is made first)."):
        print_info("Restore cancelled.")
        pause()
        return None
    ok, message = data_service.restore_database(path)
    _show_result(ok, message)
    return None


def cleanup_charts_flow():
    if not _require_admin():
        return None
    removed = chart_generator.cleanup_old_charts()
    _show_result(True, f"Removed {removed} outdated chart file(s).")
    return None
