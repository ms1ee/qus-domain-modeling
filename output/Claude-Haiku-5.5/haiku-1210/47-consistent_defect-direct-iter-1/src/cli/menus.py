"""Menu definitions and interactive flows for every role."""

from cli.console import (
    BACK,
    Menu,
    MenuOption,
    ask_password,
    ask_text,
    confirm,
    optional,
    pause,
    print_table,
    print_title,
)
from cli.help_text import show_help
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import TABLE_NAMES, db_manager
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID", 12),
    ("BookName", "Title", 24),
    ("Auth", "Author", 14),
    ("Category", "Category", 10),
    ("Publisher", "Publisher", 16),
    ("PublishTime", "Published", 10),
    ("NumStorage", "Stock", 6),
    ("NumCanBorrow", "Available", 9),
    ("NumBookinged", "Reserved", 8),
]
USER_COLUMNS = [
    ("StudentId", "Student ID", 16),
    ("Name", "Name", 16),
    ("Role", "Role", 14),
    ("tel", "Contact", 22),
    ("CreateTime", "Created", 19),
]
LOAN_COLUMNS = [
    ("StudentId", "Student ID", 14),
    ("BookId", "Book ID", 12),
    ("BookName", "Title", 24),
    ("BorrowTime", "Borrowed", 11),
    ("DueDate", "Due date", 11),
    ("Overdue", "Overdue", 8),
]
RETURN_COLUMNS = [
    ("BookId", "Book ID", 12),
    ("BookName", "Title", 24),
    ("BorrowTime", "Borrowed", 11),
    ("ReturnTime", "Returned", 11),
]
RESERVATION_COLUMNS = [
    ("BookId", "Book ID", 12),
    ("BookName", "Title", 24),
    ("BookingState", "Queue no.", 10),
    ("BorrowTime", "Reserved on", 11),
]
QUEUE_COLUMNS = [
    ("BookingState", "Queue no.", 10),
    ("StudentId", "Student ID", 16),
    ("BorrowTime", "Reserved on", 12),
]


def _current_student_id():
    return auth_service.current_student_id()


def _with_role(rows):
    return [
        dict(row, Role="Administrator" if int(row.get("IsAdmin") or 0) == 1 else "Regular user")
        for row in rows
    ]


def logout_handler():
    auth_service.logout()
    print("You have been logged out.")
    return BACK


# ---------------------------------------------------------------- main menu

def run_application():
    main_menu = Menu(
        "LIBRARY MANAGEMENT SYSTEM - MAIN MENU",
        [
            MenuOption("1", "l", "User login", login_flow),
            MenuOption("2", "r", "Register new account", register_flow),
            MenuOption("3", "s", "System information", system_info),
            MenuOption("4", None, "Help information", help_menu),
        ],
        root=True,
    )
    main_menu.run()


def login_flow():
    print_title("USER LOGIN")
    sid = ask_text("Student ID (or 'cancel'): ", validator.validate_student_id)
    if sid is None:
        return None
    password = ask_password("Password: ")
    ok, message = auth_service.login(sid, password)
    print(message)
    if not ok:
        pause()
        return None
    if auth_service.is_admin():
        admin_menu().run()
    else:
        user_menu().run()
    return None


def register_flow():
    print_title("USER REGISTRATION")
    sid = ask_text("Student ID (1-30 letters/digits, or 'cancel'): ", validator.validate_student_id)
    if sid is None:
        return None
    name = ask_text("Name (1-20 characters): ", validator.validate_name)
    if name is None:
        return None
    while True:
        password = ask_password("Password (6-40 characters): ")
        ok, message = validator.validate_password(password)
        if ok:
            break
        print(f"Input error: {message}")
    if ask_password("Confirm password: ") != password:
        print("Passwords do not match. Registration cancelled.")
        pause()
        return None
    tel = ask_text("Contact phone or e-mail (optional, Enter to skip): ", validator.validate_tel, allow_empty=True)
    if tel is None:
        return None
    ok, message = user_service.register_user(sid, name, password, tel or None)
    print(message)
    pause()
    return None


def system_info():
    print_title("SYSTEM INFORMATION")
    print(f"Database mode   : {db_mode_manager.current_mode or 'unknown'}")
    print(f"Database file   : {db_manager.db_path}")
    print(f"Connection      : {'OK' if db_manager.test_connection() else 'FAILED'}")
    for table in TABLE_NAMES:
        rows = db_manager.execute_query(f"SELECT COUNT(*) AS c FROM {table}")
        count = rows[0]["c"] if rows else "unavailable"
        print(f"Table '{table}': {count} record(s)")
        columns = db_manager.execute_query(f"PRAGMA table_info({table})")
        print("  columns: " + ", ".join(f"{c['name']} {c['type']}" for c in columns))
    print(f"Log directory   : {FILE_PATHS['log_dir']}")
    print(f"Chart directory : {FILE_PATHS['chart_dir']}")
    print(f"Backup directory: {FILE_PATHS['backup_dir']} ({len(backup_service.list_backups())} backup(s))")
    pause()
    return None


def help_menu():
    def topic(name):
        def handler():
            show_help(name)
            pause()
            return None
        return handler

    Menu(
        "HELP",
        [
            MenuOption("1", "i", "Input format instructions", topic("input")),
            MenuOption("2", "f", "Function descriptions", topic("functions")),
            MenuOption("3", "k", "Shortcut keys", topic("shortcuts")),
        ],
    ).run()
    return None


# ---------------------------------------------------------------- user menu

def user_menu():
    return Menu(
        "USER MENU",
        [
            MenuOption("1", "w", "Borrow a book", lambda: borrow_flow(True)),
            MenuOption("2", "t", "Return a book", lambda: return_flow(True)),
            MenuOption("3", "v", "Reserve a book", lambda: reserve_flow(True)),
            MenuOption("4", "f", "Search books", search_flow),
            MenuOption("5", "x", "Book status", book_status_flow),
            MenuOption("6", "m", "My circulation history", my_history_flow),
            MenuOption("7", "o", "Log out", logout_handler),
        ],
        access="user",
    )


def _ask_student_id(use_default=False):
    default = _current_student_id() if use_default else None
    hint = f" [{default}]" if default else ""
    value = ask_text(f"Student ID{hint} (or 'cancel'): ", validator.validate_student_id, allow_empty=bool(default))
    if value is None:
        return None
    return value or default


def borrow_flow(use_default=False):
    sid = _ask_student_id(use_default)
    if sid is None:
        return None
    bid = ask_text("Book ID (or 'cancel'): ", validator.validate_book_id)
    if bid is None:
        return None
    _, message = borrow_service.borrow_book(sid, bid)[0], borrow_service.borrow_book.__name__
    return _finish_borrow(sid, bid)


def _finish_borrow(sid, bid):
    ok, message = borrow_service.borrow_book(sid, bid)
    print(message)
    pause()
    return None


def return_flow(use_default=False):
    sid = _ask_student_id(use_default)
    if sid is None:
        return None
    bid = ask_text("Book ID (or 'cancel'): ", validator.validate_book_id)
    if bid is None:
        return None
    ok, message = borrow_service.return_book(sid, bid)
    print(message)
    pause()
    return None


def reserve_flow(use_default=False):
    sid = _ask_student_id(use_default)
    if sid is None:
        return None
    bid = ask_text("Book ID (or 'cancel'): ", validator.validate_book_id)
    if bid is None:
        return None
    ok, message = borrow_service.reserve_book(sid, bid)
    print(message)
    pause()
    return None


def search_flow():
    print_title("SEARCH BOOKS")
    print("Fill in one or more conditions. Leave a field blank to skip it.")
    title = ask_text("Title keyword (fuzzy match): ", allow_empty=True, allow_cancel=False)
    author = ask_text("Author (exact match): ", allow_empty=True, allow_cancel=False)
    category = ask_text("Category (exact match): ", allow_empty=True, allow_cancel=False)
    book_id = ask_text("Book ID (exact match): ", allow_empty=True, allow_cancel=False)
    publisher = ask_text("Publisher (exact match): ", allow_empty=True, allow_cancel=False)
    criteria = {
        "title": title,
        "author": author,
        "category": category,
        "book_id": book_id,
        "publisher": publisher,
    }
    criteria = {key: value for key, value in criteria.items() if value}
    rows = book_service.search_books(**criteria)
    print_table(rows, BOOK_COLUMNS)
    pause()
    return None


def book_status_flow():
    bid = ask_text("Book ID (or 'cancel'): ", validator.validate_book_id)
    if bid is None:
        return None
    status = book_service.get_book_status(bid)
    if status is None:
        print("Book not found.")
        pause()
        return None
    book = status["book"]
    print_title(f"BOOK STATUS: {book['BookName']}")
    fields = [
        ("Book ID", "BookId"), ("Title", "BookName"), ("Author", "Auth"),
        ("Category", "Category"), ("Publisher", "Publisher"), ("Published", "PublishTime"),
        ("Total copies", "NumStorage"), ("Available copies", "NumCanBorrow"),
        ("Reservations", "NumBookinged"),
    ]
    for label, key in fields:
        value = book.get(key)
        print(f"  {label:<18}: {'' if value is None else value}")
    status_text = "Available" if book["NumCanBorrow"] > 0 else "Out of stock"
    print(f"  {'Circulation':<18}: {status_text}")
    print("\nCurrent loans:")
    print_table(status["active_loans"], [("StudentId", "Student ID", 16), ("BorrowTime", "Borrowed", 12)])
    print("\nReservation queue:")
    print_table(status["reservations"], QUEUE_COLUMNS)
    pause()
    return None


def my_history_flow():
    sid = _current_student_id()
    history = borrow_service.get_user_history(sid)
    print_title(f"CIRCULATION HISTORY: {sid}")
    print("\n[Currently borrowed]")
    print_table(history["borrowing"], LOAN_COLUMNS)
    print("\n[Returned history]")
    print_table(history["returned"], RETURN_COLUMNS)
    print("\n[Active reservations]")
    print_table(history["reservations"], RESERVATION_COLUMNS)
    pause()
    return None


# ---------------------------------------------------------------- admin menu

def admin_menu():
    return Menu(
        "ADMINISTRATOR MENU",
        [
            MenuOption("1", "u", "User management", lambda: user_management_menu().run()),
            MenuOption("2", "k", "Book management", lambda: book_management_menu().run()),
            MenuOption("3", "c", "Circulation management", lambda: circulation_menu().run()),
            MenuOption("4", "s", "System statistics and charts", lambda: statistics_menu().run()),
            MenuOption("5", "d", "Data import/export and backup", lambda: data_menu().run()),
            MenuOption("6", "r", "Regular user functions", lambda: user_menu().run()),
            MenuOption("7", "o", "Log out", logout_handler),
        ],
        access="admin",
    )


def user_management_menu():
    return Menu(
        "USER MANAGEMENT",
        [
            MenuOption("1", "a", "Register a new user", register_flow),
            MenuOption("2", "l", "List all users", list_users_flow),
            MenuOption("3", "v", "View user details", view_user_flow),
            MenuOption("4", "e", "Update user information", update_user_flow),
            MenuOption("5", "r", "Change user role (permission)", set_role_flow),
            MenuOption("6", "d", "Delete user", delete_user_flow),
        ],
        access="admin",
    )


def list_users_flow():
    print_title("ALL USERS")
    print_table(_with_role(user_service.get_all_users()), USER_COLUMNS)
    pause()
    return None


def view_user_flow():
    sid = ask_text("Student ID (or 'cancel'): ", validator.validate_student_id)
    if sid is None:
        return None
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
    else:
        print_title(f"USER: {sid}")
        print(f"  Name       : {user['Name']}")
        print(f"  Role       : {'Administrator' if int(user['IsAdmin'] or 0) == 1 else 'Regular user'}")
        print(f"  Contact    : {user['tel'] or ''}")
        print(f"  Created    : {user['CreateTime']}")
        print(f"  Updated    : {user['UpdateTime']}")
    pause()
    return None


def update_user_flow():
    sid = ask_text("Student ID to update (or 'cancel'): ", validator.validate_student_id)
    if sid is None:
        return None
    if user_service.get_user_by_id(sid) is None:
        print("User not found.")
        pause()
        return None
    print("Leave a field blank to keep its current value.")
    name = ask_text("New name: ", optional(validator.validate_name), allow_empty=True)
    if name is None:
        return None
    tel = ask_text("New contact: ", optional(validator.validate_tel), allow_empty=True)
    if tel is None:
        return None
    password = ask_password("New password (blank to keep): ")
    ok, message = user_service.update_user(
        sid,
        name=name or None,
        tel=tel or None,
        password=password or None,
    )
    print(message)
    pause()
    return None


def set_role_flow():
    sid = ask_text("Student ID (or 'cancel'): ", validator.validate_student_id)
    if sid is None:
        return None
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        pause()
        return None
    current = "administrator" if int(user["IsAdmin"] or 0) == 1 else "regular user"
    print(f"Current role of {sid}: {current}")
    make_admin = confirm("Grant administrator rights? (answer 'n' to revoke)")
    if not confirm(f"Change role of {sid} to {'administrator' if make_admin else 'regular user'}?"):
        print("Role change cancelled.")
        pause()
        return None
    ok, message = user_service.set_user_role(sid, make_admin)
    print(message)
    pause()
    return None


def delete_user_flow():
    sid = ask_text("Student ID to delete (or 'cancel'): ", validator.validate_student_id)
    if sid is None:
        return None
    if user_service.get_user_by_id(sid) is None:
        print("User not found.")
        pause()
        return None
    if not confirm(f"Delete user {sid}? Their borrowing history will be removed"):
        print("Deletion cancelled.")
        pause()
        return None
    ok, message = user_service.delete_user(sid)
    print(message)
    pause()
    return None


def book_management_menu():
    return Menu(
        "BOOK MANAGEMENT",
        [
            MenuOption("1", "a", "Add a book", add_book_flow),
            MenuOption("2", "m", "Modify book information", modify_book_flow),
            MenuOption("3", "d", "Delete a book", delete_book_flow),
            MenuOption("4", "f", "Search books", search_flow),
            MenuOption("5", "l", "List all books", list_books_flow),
            MenuOption("6", "s", "Book status", book_status_flow),
        ],
        access="admin",
    )


def add_book_flow():
    print_title("ADD BOOK")
    name = ask_text("Book title (1-30 characters, or 'cancel'): ", validator.validate_book_name)
    if name is None:
        return None
    bid = ask_text("Book ID (1-30 characters, unique): ", validator.validate_book_id)
    if bid is None:
        return None
    author = ask_text("Author (1-20 characters): ", validator.validate_author)
    if author is None:
        return None
    category = ask_text("Category (optional, max 10): ", optional(validator.validate_category), allow_empty=True)
    if category is None:
        return None
    publisher = ask_text("Publisher (optional, max 30): ", optional(validator.validate_publisher), allow_empty=True)
    if publisher is None:
        return None
    publish_time = ask_text("Publication date YYYY-MM-DD (optional): ", validator.validate_optional_date, allow_empty=True)
    if publish_time is None:
        return None
    stock = ask_text("Stock quantity (non-negative integer): ", validator.validate_stock)
    if stock is None:
        return None
    ok, message = book_service.add_book(
        name, bid, author,
        category=category or None,
        publisher=publisher or None,
        publish_time=publish_time or None,
        num_storage=int(stock),
    )
    print(message)
    pause()
    return None


def modify_book_flow():
    bid = ask_text("Book ID to modify (or 'cancel'): ", validator.validate_book_id)
    if bid is None:
        return None
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("Book not found.")
        pause()
        return None
    print("Leave a field blank to keep its current value.")
    fields = {}
    prompts = [
        ("book_name", f"Title [{book['BookName']}]: ", validator.validate_book_name),
        ("auth", f"Author [{book['Auth']}]: ", validator.validate_author),
        ("category", f"Category [{book['Category'] or ''}]: ", validator.validate_category),
        ("publisher", f"Publisher [{book['Publisher'] or ''}]: ", validator.validate_publisher),
        ("publish_time", f"Publication date [{book['PublishTime'] or ''}]: ", validator.validate_optional_date),
        ("num_storage", f"Total stock [{book['NumStorage']}]: ", validator.validate_stock),
    ]
    for key, prompt, validate in prompts:
        value = ask_text(prompt, optional(validate), allow_empty=True)
        if value is None:
            return None
        if value != "":
            fields[key] = value
    if not fields:
        print("No changes entered.")
        pause()
        return None
    if "num_storage" in fields:
        fields["num_storage"] = int(fields["num_storage"])
    ok, message = book_service.update_book(bid, **fields)
    print(message)
    pause()
    return None


def delete_book_flow():
    bid = ask_text("Book ID to delete (or 'cancel'): ", validator.validate_book_id)
    if bid is None:
        return None
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("Book not found.")
        pause()
        return None
    if not confirm(f"Delete book '{book['BookName']}' ({bid})? This cannot be undone"):
        print("Deletion cancelled.")
        pause()
        return None
    ok, message = book_service.delete_book(bid)
    print(message)
    pause()
    return None


def list_books_flow():
    print_title("ALL BOOKS")
    print_table(book_service.get_all_books(), BOOK_COLUMNS)
    pause()
    return None


def circulation_menu():
    return Menu(
        "CIRCULATION MANAGEMENT",
        [
            MenuOption("1", "l", "Active loans", active_loans_flow),
            MenuOption("2", "o", "Overdue loans", overdue_loans_flow),
            MenuOption("3", "g", "Reservation queue of a book", reservation_queue_flow),
            MenuOption("4", "w", "Borrow on behalf of a user", lambda: borrow_flow(False)),
            MenuOption("5", "e", "Return on behalf of a user", lambda: return_flow(False)),
            MenuOption("6", "x", "Cancel a reservation", cancel_reservation_flow),
        ],
        access="admin",
    )


def active_loans_flow():
    print_title("ACTIVE LOANS")
    print_table(borrow_service.get_all_active_loans(), LOAN_COLUMNS)
    pause()
    return None


def overdue_loans_flow():
    print_title(f"OVERDUE LOANS (loan period {borrow_service.loan_days} days)")
    print_table(borrow_service.get_overdue_loans(), LOAN_COLUMNS)
    pause()
    return None


def reservation_queue_flow():
    bid = ask_text("Book ID (or 'cancel'): ", validator.validate_book_id)
    if bid is None:
        return None
    print_table(borrow_service.get_reservation_queue(bid), QUEUE_COLUMNS)
    pause()
    return None


def cancel_reservation_flow():
    sid = ask_text("Student ID (or 'cancel'): ", validator.validate_student_id)
    if sid is None:
        return None
    bid = ask_text("Book ID (or 'cancel'): ", validator.validate_book_id)
    if bid is None:
        return None
    ok, message = borrow_service.cancel_reservation(sid, bid)
    print(message)
    pause()
    return None


def statistics_menu():
    return Menu(
        "SYSTEM STATISTICS",
        [
            MenuOption("1", "o", "Statistics overview", statistics_overview),
            MenuOption("2", "c", "Generate statistical charts (PNG)", generate_charts_flow),
        ],
        access="admin",
    )


def statistics_overview():
    overview = stats_service.get_overview()
    print_title("SYSTEM STATISTICS")
    print(f"Total book titles   : {overview['total_books']}")
    print(f"Total copies        : {overview['total_copies']}")
    print(f"Total users         : {overview['total_users']}")
    print(f"Current loans       : {overview['active_loans']}")
    print(f"Current reservations: {overview['active_reservations']}")
    print(f"\nBooks with available stock below {overview['threshold']}:")
    print_table(overview["low_stock"], [
        ("BookId", "Book ID", 12),
        ("BookName", "Title", 28),
        ("NumCanBorrow", "Current stock", 14),
    ])
    print("\nCirculation frequency (sorted by frequency):")
    print_table(overview["frequency"], [
        ("BookId", "Book ID", 12),
        ("BookName", "Title", 28),
        ("times", "Times circulated", 18),
    ])
    pause()
    return None


def generate_charts_flow():
    paths = stats_service.generate_charts()
    if paths:
        print("Charts generated:")
        for path in paths:
            print(f"  {path}")
    else:
        print("No charts were generated.")
    pause()
    return None


def data_menu():
    return Menu(
        "DATA IMPORT / EXPORT AND BACKUP",
        [
            MenuOption("1", "u", "Export users to CSV", export_users_action),
            MenuOption("2", "k", "Export books to JSON", export_books_action),
            MenuOption("3", "i", "Import users (JSON or CSV)", import_users_action),
            MenuOption("4", "m", "Import books (JSON or CSV)", import_books_action),
            MenuOption("5", "p", "Create database backup now", backup_now_action),
            MenuOption("6", "l", "List backups", list_backups_action),
            MenuOption("7", "r", "Restore database from backup", restore_action),
            MenuOption("8", "a", "Start periodic automatic backup", auto_backup_action),
        ],
        access="admin",
    )


def _report_path(path, label):
    if path:
        print(f"{label} written to: {path}")
    else:
        print(f"{label} failed. See logs/system.log for details.")
    pause()
    return None


def export_users_action():
    return _report_path(data_io_service.export_users_csv(), "User export")


def export_books_action():
    return _report_path(data_io_service.export_books_json(), "Book export")


def _ask_file_path():
    value = ask_text("Path to data file (.json or .csv, or 'cancel'): ", allow_empty=False)
    if value is None:
        return None
    return value.strip().strip('"').strip("'")


def import_users_action():
    path = _ask_file_path()
    if path is None:
        return None
    ok, message = data_io_service.import_users(path)
    print(message)
    pause()
    return None


def import_books_action():
    path = _ask_file_path()
    if path is None:
        return None
    ok, message = data_io_service.import_books(path)
    print(message)
    pause()
    return None


def backup_now_action():
    path = backup_service.backup_database()
    return _report_path(path, "Backup")


def list_backups_action():
    print_title("DATABASE BACKUPS")
    backups = backup_service.list_backups()
    if not backups:
        print("No backups found.")
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {path}")
    pause()
    return None


def restore_action():
    backups = backup_service.list_backups()
    if backups:
        for index, path in enumerate(backups, start=1):
            print(f"  {index}. {path}")
    choice = ask_text("Enter a backup number or a full file path (or 'cancel'): ", allow_empty=False)
    if choice is None:
        return None
    path = backups[int(choice) - 1] if choice.isdigit() and 0 < int(choice) <= len(backups) else choice
    if not confirm("Restoring replaces the current database. Continue?"):
        print("Restore cancelled.")
        pause()
        return None
    ok, message = backup_service.restore_database(path)
    print(message)
    pause()
    return None


def auto_backup_action():
    started = backup_service.start_auto_backup()
    if started:
        print("Periodic automatic backup started (interval from configuration).")
    else:
        print("Automatic backup is already running.")
    pause()
    return None
