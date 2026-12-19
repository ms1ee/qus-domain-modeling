"""Multi-level command-line menus for the Library Management System."""
from datetime import date, datetime, timedelta

from cli.console import (
    BackToMenu,
    ExitProgram,
    Menu,
    MenuEntry,
    print_banner,
    read_confirm,
    read_input,
    read_secret,
    read_valid,
)
from config.database_mode import db_mode_manager
from config.settings import APP_NAME, DATE_FORMAT, FILE_PATHS, LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import db_manager
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID", 12),
    ("BookName", "Title", 24),
    ("Auth", "Author", 12),
    ("Category", "Category", 10),
    ("Publisher", "Publisher", 14),
    ("NumStorage", "Stock", 6),
    ("NumCanBorrow", "Avail", 6),
    ("NumBookinged", "Resv", 6),
]


# ----------------------------------------------------------------- helpers

def _print_table(rows, columns):
    if not rows:
        print("  (no records)")
        return
    header = "  " + " | ".join(f"{title:<{width}}" for _, title, width in columns)
    print(header)
    print("  " + "-" * (len(header) - 2))
    for row in rows:
        cells = []
        for key, _, width in columns:
            value = "" if row.get(key) is None else str(row.get(key))
            cells.append(f"{value[:width]:<{width}}")
        print("  " + " | ".join(cells))


def _print_books(rows):
    _print_table(rows, BOOK_COLUMNS)


def _is_admin():
    return auth_service.is_admin()


def _require_admin():
    if not _is_admin():
        print("Access denied: administrator privileges are required for this function.")
        return False
    return True


def _current_student_id():
    return auth_service.current_user["StudentId"]


def _ask_student_id(prompt, default=None):
    while True:
        value = read_input(prompt)
        if value == "" and default:
            return default
        ok, message = validator.validate_student_id(value)
        if ok:
            return value
        print(f"  ! {message} (type /back to cancel)")


def _ask_book_id(prompt):
    return read_valid(prompt, validator.validate_book_id)


def _ask_optional(prompt):
    value = read_input(prompt)
    return value or None


def _ask_change(label, checker, current):
    while True:
        value = read_input(f"{label} [{current if current is not None else ''}]: ")
        if value == "":
            return None
        ok, message = checker(value)
        if ok:
            return value
        print(f"  ! {message} (type /back to cancel)")


def _is_overdue(borrow_time):
    try:
        borrowed = datetime.strptime(borrow_time, DATE_FORMAT).date()
    except (TypeError, ValueError):
        return False
    return date.today() > borrowed + timedelta(days=LOAN_PERIOD_DAYS)


def _due_text(borrow_time):
    try:
        borrowed = datetime.strptime(borrow_time, DATE_FORMAT).date()
    except (TypeError, ValueError):
        return "unknown"
    return (borrowed + timedelta(days=LOAN_PERIOD_DAYS)).strftime(DATE_FORMAT)


def _report(result):
    ok, message = result
    print(("[SUCCESS] " if ok else "[FAILED] ") + message)


# ----------------------------------------------------------------- circulation actions

def borrow_action(default_to_current=False):
    default = _current_student_id() if default_to_current else None
    student_id = _ask_student_id("Student ID (Enter = your ID): " if default else "Borrower student ID: ", default)
    book_id = _ask_book_id("Book ID to borrow: ")
    _report(borrow_service.borrow_book(student_id, book_id))


def return_action(default_to_current=False):
    default = _current_student_id() if default_to_current else None
    student_id = _ask_student_id("Student ID (Enter = your ID): " if default else "Borrower student ID: ", default)
    book_id = _ask_book_id("Book ID to return: ")
    _report(borrow_service.return_book(student_id, book_id))


def reserve_action(default_to_current=False):
    default = _current_student_id() if default_to_current else None
    student_id = _ask_student_id("Student ID (Enter = your ID): " if default else "Student ID: ", default)
    book_id = _ask_book_id("Book ID to reserve: ")
    _report(borrow_service.reserve_book(student_id, book_id))


def history_action(student_id=None):
    sid = student_id or _ask_student_id("Student ID: ")
    data = borrow_service.get_user_history(sid)
    if data is None:
        print("[FAILED] Unable to retrieve the circulation history right now.")
        return
    print(f"\n--- Currently borrowed by {sid} ---")
    if not data["current"]:
        print("  (none)")
    for row in data["current"]:
        status = "OVERDUE" if _is_overdue(row["BorrowTime"]) else "on time"
        print(f"  {row['BookId']}  {row['BookName']}  borrowed {row['BorrowTime']}  due {_due_text(row['BorrowTime'])}  [{status}]")
    print("--- Reservations ---")
    if not data["reservations"]:
        print("  (none)")
    for row in data["reservations"]:
        print(f"  {row['BookId']}  {row['BookName']}  queue position {row['BookingState']}")
    print("--- Past records (returned) ---")
    if not data["returned"]:
        print("  (none)")
    for row in data["returned"]:
        print(f"  {row['BookId']}  {row['BookName']}  borrowed {row['BorrowTime']}  returned {row['ReturnTime']}")


def book_status_action():
    book_id = _ask_book_id("Book ID: ")
    status = borrow_service.get_book_status(book_id)
    if status is None:
        print("[FAILED] Book not found.")
        return
    book = status["book"]
    print(f"\nTitle: {book['BookName']}\nBook ID: {book['BookId']}\nAuthor: {book['Auth']}")
    print(f"Category: {book['Category'] or '-'}\nPublisher: {book['Publisher'] or '-'}")
    print(f"Publication date: {book['PublishTime'] or '-'}")
    print(f"Stock: {book['NumStorage']}  Available: {book['NumCanBorrow']}  Reserved: {book['NumBookinged']}")
    print(f"Total circulation records: {status['history_count']}")
    print("Active loans:")
    for loan in status["active_loans"] or []:
        print(f"  student {loan['StudentId']} since {loan['BorrowTime']}")
    if not status["active_loans"]:
        print("  (none)")
    print("Reservation queue:")
    for res in status["reservations"] or []:
        print(f"  {res['BookingState']}. student {res['StudentId']}")
    if not status["reservations"]:
        print("  (none)")


def search_books_action():
    print("Leave a field empty to skip it. Filled fields are combined (AND).")
    title = _ask_optional("Title keyword (fuzzy): ")
    author = _ask_optional("Author (exact): ")
    category = _ask_optional("Category (exact): ")
    book_id = _ask_optional("Book ID (exact): ")
    publisher = _ask_optional("Publisher (exact): ")
    if not any([title, author, category, book_id, publisher]):
        print("Please provide at least one search condition.")
        return
    rows = book_service.search_books(title=title, author=author, category=category, book_id=book_id, publisher=publisher)
    print(f"Found {len(rows)} book(s):")
    _print_books(rows)


# ----------------------------------------------------------------- book management (admin)

def add_book_action():
    if not _require_admin():
        return
    title = read_valid("Book title (1-30 chars): ", validator.validate_book_name)
    book_id = _ask_book_id("Book ID (letters, digits, hyphen; 1-30 chars): ")
    author = read_valid("Author (1-20 chars): ", validator.validate_author)
    category = read_valid("Category (optional, 1-10 chars): ", validator.validate_category, optional=True)
    publisher = read_valid("Publisher (optional, 1-30 chars): ", validator.validate_publisher, optional=True)
    publish_time = read_valid("Publication date (YYYY-MM-DD, optional): ", validator.validate_date, optional=True)
    stock = read_valid("Stock quantity (non-negative integer): ", validator.validate_quantity)
    _report(
        book_service.add_book(
            title,
            book_id,
            author,
            category or None,
            publisher or None,
            publish_time or None,
            int(stock),
        )
    )


def modify_book_action():
    if not _require_admin():
        return
    book_id = _ask_book_id("Book ID to modify: ")
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("[FAILED] Book not found.")
        return
    _print_books([book])
    print("Press Enter to keep the current value.")
    changes = {
        "book_name": _ask_change("New title", validator.validate_book_name, book["BookName"]),
        "auth": _ask_change("New author", validator.validate_author, book["Auth"]),
        "category": _ask_change("New category", validator.validate_category, book["Category"]),
        "publisher": _ask_change("New publisher", validator.validate_publisher, book["Publisher"]),
        "publish_time": _ask_change("New publication date", validator.validate_date, book["PublishTime"]),
        "num_storage": _ask_change("New stock quantity", validator.validate_quantity, book["NumStorage"]),
    }
    changes = {key: value for key, value in changes.items() if value is not None}
    if "num_storage" in changes:
        changes["num_storage"] = int(changes["num_storage"])
    if not changes:
        print("No changes were entered.")
        return
    _report(book_service.update_book(book_id, **changes))


def delete_book_action():
    if not _require_admin():
        return
    book_id = _ask_book_id("Book ID to delete: ")
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("[FAILED] Book not found.")
        return
    _print_books([book])
    if not read_confirm(f"Are you sure you want to delete '{book['BookName']}'?"):
        print("Deletion cancelled.")
        return
    _report(book_service.delete_book(book_id))


def list_books_action():
    _print_books(book_service.get_all_books())


# ----------------------------------------------------------------- user management (admin)

def list_users_action():
    if not _require_admin():
        return
    users = user_service.get_all_users()
    rows = [dict(u, Role="Admin" if int(u["IsAdmin"] or 0) == 1 else "User") for u in users]
    _print_table(rows, [("StudentId", "Student ID", 14), ("Name", "Name", 18), ("Role", "Role", 6), ("tel", "Contact", 20)])


def add_user_action():
    if not _require_admin():
        return
    _register_prompt(as_admin_flow=True)


def _register_prompt(as_admin_flow=False):
    student_id = _ask_student_id("Student ID (letters/digits, max 20): ")
    name = read_valid("Name (1-20 chars): ", validator.validate_name)
    password = _ask_new_password()
    tel = read_valid("Contact (phone/email, optional): ", validator.validate_tel, optional=True)
    _report(user_service.register_user(student_id, name, password, tel or None))
    if as_admin_flow and read_confirm("Grant administrator privileges to this user?"):
        _report(user_service.set_admin_permission(student_id, True))


def _ask_new_password():
    while True:
        password = read_secret("Password (6-32 chars): ")
        ok, message = validator.validate_password(password)
        if not ok:
            print(f"  ! {message} (type /back to cancel)")
            continue
        confirm = read_secret("Confirm password: ")
        if confirm != password:
            print("  ! Passwords do not match. Please try again.")
            continue
        return password


def update_user_action():
    if not _require_admin():
        return
    student_id = _ask_student_id("Student ID to update: ")
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("[FAILED] User not found.")
        return
    print(f"Current: {user['StudentId']} | {user['Name']} | contact: {user['tel'] or '-'}")
    print("Press Enter to keep the current value.")
    name = _ask_change("New name", validator.validate_name, user["Name"])
    password = read_secret("New password (Enter to keep): ")
    if password == "":
        password = None
    elif not validator.validate_password(password)[0]:
        print("[FAILED] Password must be 6-32 characters long.")
        return
    tel_text = read_input("New contact (Enter to keep, '-' to clear): ")
    tel = None
    if tel_text == "-":
        tel = ""
    elif tel_text:
        ok, message = validator.validate_tel(tel_text)
        if not ok:
            print(f"[FAILED] {message}")
            return
        tel = tel_text
    _report(user_service.update_user(student_id, name=name, password=password, tel=tel))


def delete_user_action():
    if not _require_admin():
        return
    student_id = _ask_student_id("Student ID to delete: ")
    if user_service.get_user_by_id(student_id) is None:
        print("[FAILED] User not found.")
        return
    if not read_confirm(f"Are you sure you want to delete user '{student_id}' and their history?"):
        print("Deletion cancelled.")
        return
    _report(user_service.delete_user(student_id))


def set_permission_action():
    if not _require_admin():
        return
    student_id = _ask_student_id("Student ID: ")
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("[FAILED] User not found.")
        return
    current = "administrator" if int(user["IsAdmin"] or 0) == 1 else "regular user"
    print(f"Current role: {current}")
    make_admin = read_input("New role - 1 = administrator, 0 = regular user: ")
    if make_admin not in ("0", "1"):
        print("[FAILED] Please enter 0 or 1.")
        return
    if not read_confirm(f"Change the role of '{student_id}' to {'administrator' if make_admin == '1' else 'regular user'}?"):
        print("Change cancelled.")
        return
    _report(user_service.set_admin_permission(student_id, make_admin == "1"))


# ----------------------------------------------------------------- circulation management (admin)

def active_loans_action():
    if not _require_admin():
        return
    loans = borrow_service.get_all_active_loans()
    rows = [dict(loan, Due=_due_text(loan["BorrowTime"]), Overdue="YES" if _is_overdue(loan["BorrowTime"]) else "no") for loan in loans]
    _print_table(
        rows,
        [
            ("StudentId", "Student ID", 14),
            ("BookId", "Book ID", 12),
            ("BookName", "Title", 24),
            ("BorrowTime", "Borrowed", 11),
            ("Due", "Due", 11),
            ("Overdue", "Overdue", 7),
        ],
    )


# ----------------------------------------------------------------- statistics (admin)

def overview_action():
    if not _require_admin():
        return
    overview = stats_service.get_overview()
    if overview is None:
        print("[FAILED] Statistics are unavailable right now.")
        return
    print(f"Total books       : {overview['total_books']}")
    print(f"Total users       : {overview['total_users']}")
    print(f"Total copies      : {overview['total_copies']}")
    print(f"Available copies  : {overview['available_copies']}")
    print(f"Current loans     : {overview['current_loans']}")
    print(f"Current reservations: {overview['current_reservations']}")
    print(f"\nBooks with insufficient stock (fewer than {LOW_STOCK_THRESHOLD} copies):")
    _print_table(stats_service.get_low_stock_books(), [("BookName", "Title", 30), ("BookId", "Book ID", 12), ("NumStorage", "Stock", 6)])
    print("\nCirculation frequency (most circulated first):")
    freq = stats_service.get_circulation_frequency()
    _print_table(freq, [("BookId", "Book ID", 12), ("BookName", "Title", 30), ("times", "Times", 6)])


def charts_action():
    if not _require_admin():
        return
    paths = stats_service.generate_charts()
    if not paths:
        print("[FAILED] No charts were generated (there may be no data yet).")
        return
    print("Charts saved:")
    for path in paths:
        print(f"  {path}")


# ----------------------------------------------------------------- data management (admin)

def backup_action():
    if not _require_admin():
        return
    path = backup_service.create_backup()
    if path:
        print(f"[SUCCESS] Backup saved to {path}")
    else:
        print("[FAILED] Backup could not be created. See logs for details.")


def restore_action():
    if not _require_admin():
        return
    backups = backup_service.list_backups()
    if not backups:
        print("No backup files found in data/backup.")
        return
    for index, path in enumerate(backups, start=1):
        print(f"  [{index}] {path}")
    choice = read_input("Backup number to restore (or /back): ")
    if not choice.isdigit() or not (1 <= int(choice) <= len(backups)):
        print("[FAILED] Invalid selection.")
        return
    selected = backups[int(choice) - 1]
    if not read_confirm("Restoring replaces the current database. Continue?"):
        print("Restore cancelled.")
        return
    if backup_service.restore_backup(selected):
        print("[SUCCESS] Database restored. A safety backup of the previous data was created.")
    else:
        print("[FAILED] Restore failed; the current database was not replaced.")


def export_users_action():
    if not _require_admin():
        return
    path = data_io_service.export_users_csv()
    print(f"[SUCCESS] Users exported to {path}" if path else "[FAILED] User export failed.")


def export_books_action():
    if not _require_admin():
        return
    path = data_io_service.export_books_json()
    print(f"[SUCCESS] Books exported to {path}" if path else "[FAILED] Book export failed.")


def _ask_file_path():
    path = read_input("Path to the data file (.json or .csv): ").strip().strip('"')
    return path


def import_users_action():
    if not _require_admin():
        return
    ok, message = data_io_service.import_users(_ask_file_path())
    print(("[SUCCESS] " if ok else "[FAILED] ") + message)


def import_books_action():
    if not _require_admin():
        return
    ok, message = data_io_service.import_books(_ask_file_path())
    print(("[SUCCESS] " if ok else "[FAILED] ") + message)


# ----------------------------------------------------------------- help & system info

def _help_inputs():
    print(
        "\nInput formats:\n"
        "  Student ID : 1-20 letters/digits only, no spaces or symbols.\n"
        "  Password   : 6-32 characters.\n"
        "  Name       : 1-20 characters (letters, digits, spaces, . ' -).\n"
        "  Contact    : phone number (digits, + - ( ) allowed) or email address, max 30.\n"
        "  Book ID    : 1-30 letters/digits/hyphens (ISBN recommended).\n"
        "  Title      : 1-30 characters.   Author: 1-20 characters.\n"
        "  Category   : up to 10 characters.   Publisher: up to 30 characters.\n"
        "  Dates      : YYYY-MM-DD (for example 2024-03-15).\n"
        "  Quantity   : non-negative whole number.\n"
    )


def _help_functions():
    print(
        "\nFunctions:\n"
        "  Login / Register : sign in, or create a regular user account.\n"
        "  Borrow           : borrow a book without logging in (max 5 for users, 10 for administrators, 2 copies per title).\n"
        "  Return           : return a borrowed book; the reservation queue is processed automatically.\n"
        "  Reserve          : join the queue for a book that has no copies available.\n"
        "  Search           : fuzzy title search plus exact author/category/ID/publisher filters.\n"
        "  History          : current loans (with overdue flags), reservations and past records.\n"
        "  Book status      : detailed book information and circulation status.\n"
        "  User management  : list, add, update, delete users and change roles (admin).\n"
        "  Book management  : add, modify, delete books (admin).\n"
        "  Statistics       : totals, low stock, circulation ranking and PNG charts (admin).\n"
        "  Data management  : backup/restore, export users (CSV) and books (JSON), import (admin).\n"
    )


def _help_shortcuts():
    print(
        "\nShortcut keys:\n"
        "  Type the number or the letter shown in brackets.\n"
        "  h = help    b = back to the previous menu    q = quit the program\n"
        "  /back = cancel the form you are filling in and return to the menu\n"
        "  Press Enter on an optional prompt to skip it or keep the current value.\n"
    )


def build_help_menu():
    return Menu(
        "HELP",
        [
            MenuEntry("1", "i", "Input format instructions", _help_inputs),
            MenuEntry("2", "f", "Function descriptions", _help_functions),
            MenuEntry("3", "s", "Shortcut key prompts", _help_shortcuts),
            MenuEntry("0", "b", "Back", None),
        ],
    )


def system_info_action():
    print(f"\nApplication      : {APP_NAME}")
    print(f"Database mode    : {db_mode_manager.mode} ({db_mode_manager.reason})")
    print(f"Database file    : {db_manager.db_path}")
    print(f"Connection status: {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"Logged-in user   : {auth_service.current_user['StudentId'] if auth_service.current_user else 'none'}")
    print(f"Charts directory : {FILE_PATHS['charts_dir']}")
    print(f"Backup directory : {FILE_PATHS['backup_dir']}")
    print(f"Log directory    : {FILE_PATHS['log_dir']}")


# ----------------------------------------------------------------- public flows

def register_flow():
    print("Create a regular user account. Type /back at any prompt to cancel.")
    _register_prompt(as_admin_flow=False)


def login_flow():
    student_id = _ask_student_id("Student ID: ")
    password = read_secret("Password: ")
    ok, message = auth_service.login(student_id, password)
    print(message)
    if not ok:
        return
    try:
        if _is_admin():
            build_admin_menu().run()
        else:
            build_user_menu().run()
    finally:
        auth_service.logout()
        print("You have been logged out.")


def _exit_program():
    raise ExitProgram()


# ----------------------------------------------------------------- menu builders

def build_user_menu():
    return Menu(
        "REGULAR USER MENU",
        [
            MenuEntry("1", "o", "Borrow book", lambda: borrow_action(default_to_current=True)),
            MenuEntry("2", "t", "Return book", lambda: return_action(default_to_current=True)),
            MenuEntry("3", "v", "Reserve book (queue when out of stock)", lambda: reserve_action(default_to_current=True)),
            MenuEntry("4", "s", "Search books", search_books_action),
            MenuEntry("5", "m", "My circulation history", lambda: history_action(_current_student_id())),
            MenuEntry("6", "k", "Book status", book_status_action),
            MenuEntry("0", "b", "Back", None),
        ],
    )


def build_book_menu():
    return Menu(
        "BOOK MANAGEMENT",
        [
            MenuEntry("1", "a", "Add book", add_book_action),
            MenuEntry("2", "m", "Modify book", modify_book_action),
            MenuEntry("3", "x", "Delete book", delete_book_action),
            MenuEntry("4", "s", "Search books", search_books_action),
            MenuEntry("5", "k", "Book status", book_status_action),
            MenuEntry("6", "l", "List all books", list_books_action),
            MenuEntry("0", "b", "Back", None),
        ],
    )


def build_user_mgmt_menu():
    return Menu(
        "USER MANAGEMENT",
        [
            MenuEntry("1", "l", "List users", list_users_action),
            MenuEntry("2", "a", "Add user", add_user_action),
            MenuEntry("3", "u", "Update user", update_user_action),
            MenuEntry("4", "x", "Delete user", delete_user_action),
            MenuEntry("5", "p", "Set user permission (admin/regular)", set_permission_action),
            MenuEntry("0", "b", "Back", None),
        ],
    )


def build_circulation_menu():
    return Menu(
        "CIRCULATION MANAGEMENT",
        [
            MenuEntry("1", "o", "Borrow book for a student", lambda: borrow_action(False)),
            MenuEntry("2", "t", "Return book for a student", lambda: return_action(False)),
            MenuEntry("3", "v", "Reserve book for a student", lambda: reserve_action(False)),
            MenuEntry("4", "l", "List all active loans", active_loans_action),
            MenuEntry("5", "h2", "View a student's circulation history", lambda: history_action()),
            MenuEntry("0", "b", "Back", None),
        ],
    )


def build_stats_menu():
    return Menu(
        "SYSTEM STATISTICS",
        [
            MenuEntry("1", "o", "Overview, low stock and circulation ranking", overview_action),
            MenuEntry("2", "c", "Generate statistical charts (PNG)", charts_action),
            MenuEntry("0", "b", "Back", None),
        ],
    )


def build_data_menu():
    return Menu(
        "DATA MANAGEMENT",
        [
            MenuEntry("1", "a", "Create database backup", backup_action),
            MenuEntry("2", "r", "Restore database from backup", restore_action),
            MenuEntry("3", "u", "Export users (CSV)", export_users_action),
            MenuEntry("4", "e", "Export books (JSON)", export_books_action),
            MenuEntry("5", "i", "Import users (JSON or CSV)", import_users_action),
            MenuEntry("6", "g", "Import books (JSON or CSV)", import_books_action),
            MenuEntry("0", "b", "Back", None),
        ],
    )


def build_admin_menu():
    return Menu(
        "ADMINISTRATOR MENU",
        [
            MenuEntry("1", "u", "User management", lambda: _sub(build_user_mgmt_menu)),
            MenuEntry("2", "g", "Book management", lambda: _sub(build_book_menu)),
            MenuEntry("3", "c", "Circulation management", lambda: _sub(build_circulation_menu)),
            MenuEntry("4", "y", "System statistics", lambda: _sub(build_stats_menu)),
            MenuEntry("5", "d", "Data import / export / backup", lambda: _sub(build_data_menu)),
            MenuEntry("6", "f", "Regular user functions", lambda: _sub(build_user_menu)),
            MenuEntry("0", "b", "Logout (back to main menu)", None),
        ],
    )


def _sub(builder):
    builder().run()


def build_main_menu():
    return Menu(
        APP_NAME.upper() + " - MAIN MENU",
        [
            MenuEntry("1", "l", "User login", login_flow),
            MenuEntry("2", "r", "User registration", register_flow),
            MenuEntry("3", "i", "System information", system_info_action),
            MenuEntry("4", "h", "Help information", lambda: _sub(build_help_menu)),
            MenuEntry("5", "o", "Borrow a book (no login required)", lambda: borrow_action(False)),
            MenuEntry("0", "x", "Exit system", _exit_program),
        ],
    )
