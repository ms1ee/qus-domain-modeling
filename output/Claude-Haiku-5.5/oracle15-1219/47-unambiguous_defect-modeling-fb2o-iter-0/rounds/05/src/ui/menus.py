"""Multi-level command-line menus: main, user, administrator and their sub-menus."""
import functools
from datetime import date, datetime, timedelta

from config.database_mode import db_mode_manager
from config.settings import (
    APP_NAME,
    APP_VERSION,
    FILE_PATHS,
    LOAN_PERIOD_DAYS,
    LOW_STOCK_THRESHOLD,
    MAX_BORROW_ADMIN,
    MAX_BORROW_USER,
    PASSWORD_MAX_LEN,
    PASSWORD_MIN_LEN,
)
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.import_export_service import import_export_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui.console import (
    CANCEL_WORD,
    ask_password,
    ask_text,
    ask_yes_no,
    confirm_action,
    pause,
    print_table,
    print_title,
    prompt,
    run_menu,
)
from utils.database import db_manager
from utils.validators import validator

_CANCEL = object()


def _admin_required(func):
    """Permission check executed before every administrator function."""

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_admin():
            print("  Permission denied: administrator rights are required for this function.")
            pause()
            return None
        return func(*args, **kwargs)

    return wrapper


def _show_result(ok, message):
    print(("  [SUCCESS] " if ok else "  [FAILED] ") + message)


def _current_user():
    return auth_service.current_user


def _due_info(borrow_time):
    try:
        borrowed = datetime.strptime(str(borrow_time)[:10], "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return "-", False
    due = borrowed + timedelta(days=LOAN_PERIOD_DAYS)
    return due.isoformat(), date.today() > due


def _print_loans(loans):
    rows = []
    for item in loans:
        due, overdue = _due_info(item.get("BorrowTime"))
        rows.append([
            item.get("StudentId"), item.get("Name"), item.get("BookId"), item.get("BookName"),
            item.get("BorrowTime"), due, "OVERDUE" if overdue else "On time",
        ])
    print_table(["Student ID", "Name", "Book ID", "Title", "Borrowed", "Due", "Status"], rows)


def _print_books(books):
    rows = [[b.book_id, b.book_name, b.author, b.category, b.publisher, b.publish_time,
             b.num_storage, b.num_can_borrow, b.num_booking] for b in books]
    print_table(["Book ID", "Title", "Author", "Category", "Publisher", "Published",
                 "Stock", "Available", "Reserved"], rows)


def _print_book_details(book):
    print_title(f"BOOK DETAILS: {book.book_name}")
    fields = [
        ("Book ID", book.book_id), ("Title", book.book_name), ("Author", book.author),
        ("Category", book.category), ("Publisher", book.publisher), ("Publish date", book.publish_time),
        ("Stock", book.num_storage), ("Available", book.num_can_borrow), ("Reservations", book.num_booking),
        ("Low stock", "YES" if book.is_low_stock else "no"),
    ]
    for label, value in fields:
        shown = "-" if value is None or value == "" else value
        print(f"  {label:<14}: {shown}")


def _ask_book_id():
    return ask_text("Book ID", validate=validator.validate_book_id)


def _ask_student_id():
    return ask_text("Student ID", validate=validator.validate_student_id)


def _ask_update(label, current, validate=None, clearable=False):
    """Prompt for an optional change. Returns _CANCEL, None (keep current) or the new value."""
    hint = "Enter=keep" + (", '-'=clear" if clearable else "") + f", {CANCEL_WORD}=cancel"
    while True:
        raw = prompt(f"{label} [{current if current not in (None, '') else '-'}] ({hint}): ")
        if raw.lower() == CANCEL_WORD:
            return _CANCEL
        if raw == "":
            return None
        if clearable and raw == "-":
            return ""
        if validate is not None:
            ok, err = validate(raw)
            if not ok:
                print(f"  Invalid input: {err}")
                continue
        return raw


# ---------------------------------------------------------------- shared flows

def register_flow():
    print_title("USER REGISTRATION")
    print("  Enter your basic information. Type /b at any prompt to cancel.")
    sid = ask_text("Student ID (4-12 letters/digits)", validate=validator.validate_student_id)
    if sid is None:
        return
    name = ask_text("Name", validate=validator.validate_name)
    if name is None:
        return
    password = _ask_new_password()
    if password is None:
        return
    tel = ask_text("Contact (phone or e-mail)", validate=validator.validate_tel, optional=True)
    if tel is None:
        return
    ok, message = user_service.register_user(sid, name, password, tel or None)
    _show_result(ok, message)
    pause()


def _ask_new_password():
    while True:
        password = ask_password(f"Password ({PASSWORD_MIN_LEN}-{PASSWORD_MAX_LEN} characters)")
        if password is None:
            return None
        ok, err = validator.validate_password(password)
        if not ok:
            print(f"  Invalid input: {err}")
            continue
        confirm = ask_password("Confirm password")
        if confirm is None:
            return None
        if confirm != password:
            print("  The passwords do not match. Please try again.")
            continue
        return password


def _do_borrow(student_id):
    print_title("BORROW BOOK")
    book_id = _ask_book_id()
    if book_id is None:
        return
    ok, message = borrow_service.borrow_book(student_id, book_id)
    _show_result(ok, message)
    pause()


def _do_return(student_id):
    print_title("RETURN BOOK")
    loans = borrow_service.get_user_loans(student_id)["borrowed"]
    if not loans:
        print("  No borrowed books found for this student.")
        pause()
        return
    _print_loans(loans)
    book_id = _ask_book_id()
    if book_id is None:
        return
    ok, message = borrow_service.return_book(student_id, book_id)
    _show_result(ok, message)
    pause()


def _do_reserve(student_id):
    print_title("RESERVE BOOK")
    print("  Reservations are for books that are currently out of stock.")
    book_id = _ask_book_id()
    if book_id is None:
        return
    ok, message = borrow_service.reserve_book(student_id, book_id)
    _show_result(ok, message)
    pause()


def _show_history(student_id):
    data = borrow_service.get_user_loans(student_id)
    print_title("CURRENTLY BORROWED")
    _print_loans(data["borrowed"])
    print_title("RESERVATIONS")
    print_table(["Book ID", "Title", "Queue position"],
                [[r["BookId"], r["BookName"], r["BookingState"]] for r in data["reservations"]])
    print_title("PAST RECORDS (RETURNED)")
    print_table(["Book ID", "Title", "Borrowed", "Returned"],
                [[r["BookId"], r["BookName"], r["BorrowTime"], r["ReturnTime"]] for r in data["history"]])
    pause()


# ---------------------------------------------------------------- main & login

def main_menu():
    run_menu(
        f"MAIN MENU - {APP_NAME} v{APP_VERSION}",
        [
            ("1", "l", "User login", login_flow),
            ("2", "r", "User registration", register_flow),
            ("3", "i", "System information", show_system_info),
            ("4", "", "Help information", show_help),
        ],
        back_label="Exit system",
        help_handler=show_help,
    )


def login_flow():
    sid = _ask_student_id()
    if sid is None:
        return
    password = ask_password("Password", allow_empty=True)
    if password is None:
        return
    ok, message = auth_service.login(sid, password)
    _show_result(ok, message)
    if not ok:
        pause()
        return
    try:
        if auth_service.is_admin():
            admin_menu()
        else:
            user_menu()
    finally:
        auth_service.logout()


def create_initial_admin():
    """First-time setup: create the first administrator account when none exists."""
    print_title("FIRST-TIME SETUP: ADMINISTRATOR ACCOUNT")
    print("  No administrator account exists yet. An administrator is required to manage the system.")
    if not ask_yes_no("Create the administrator account now?"):
        print("  Skipped. Some administrative functions will be unavailable until an administrator exists.")
        return
    while user_service.count_admins() == 0:
        sid = ask_text("Administrator student ID", validate=validator.validate_student_id)
        if sid is None:
            return
        name = ask_text("Name", validate=validator.validate_name)
        if name is None:
            return
        password = _ask_new_password()
        if password is None:
            return
        ok, message = user_service.register_user(sid, name, password, None)
        if not ok:
            _show_result(False, message)
            continue
        ok, message = user_service.set_permission(sid, 1)
        _show_result(ok, message)


def show_system_info():
    summary = stats_service.get_summary()
    print_title("SYSTEM INFORMATION")
    print(f"  Application   : {APP_NAME} v{APP_VERSION}")
    print(f"  Database mode : {db_mode_manager.mode or 'sqlite'}")
    print(f"  Database file : {db_manager.db_path}")
    print(f"  Connection    : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"  Books / Users : {summary['total_books']} / {summary['total_users']}")
    print(f"  Active loans  : {summary['active_loans']}")
    print(f"  Log file      : {FILE_PATHS['log_file']}")
    print(f"  Chart folder  : {FILE_PATHS['chart_dir']}")
    print(f"  Backup folder : {FILE_PATHS['backup_dir']} ({len(backup_service.list_backups())} backup file(s))")
    pause()


# ---------------------------------------------------------------- help

def show_help():
    run_menu(
        "HELP",
        [
            ("1", "", "Input format instructions", _help_input),
            ("2", "", "Function descriptions", _help_functions),
            ("3", "", "Shortcut keys", _help_shortcuts),
        ],
        back_label="Back",
    )


def _help_input():
    print_title("INPUT FORMAT INSTRUCTIONS")
    print(f"  Student ID : {4}-{12} letters or digits only, e.g. 20230001")
    print(f"  Name       : 1-20 characters (Chinese or English letters, spaces, . ' -)")
    print(f"  Password   : {PASSWORD_MIN_LEN}-{PASSWORD_MAX_LEN} characters")
    print("  Contact    : optional phone number (digits, + - spaces) or e-mail address")
    print("  Book ID    : 1-30 letters, digits or hyphens (ISBN recommended)")
    print("  Title/Author/Category/Publisher: length limits apply; special symbols are rejected")
    print("  Dates      : YYYY-MM-DD, must be a real calendar date")
    print("  Stock      : non-negative whole number")
    print("  File paths for import/export: .json or .csv files")
    pause()


def _help_functions():
    print_title("FUNCTION DESCRIPTIONS")
    print(f"  Borrow : up to {MAX_BORROW_USER} books for regular users, {MAX_BORROW_ADMIN} for administrators.")
    print(f"           Loan period is {LOAN_PERIOD_DAYS} days. Out-of-stock books cannot be borrowed.")
    print("  Return : returns a borrowed book, restores stock and reports overdue returns.")
    print("  Reserve: queues for an out-of-stock book; the first in line gets the next returned copy.")
    print("  Query  : search books (title, author, category, ID, publisher), view book status,")
    print("           and view your own borrowed, reserved and past records.")
    print(f"  Admin  : user, book and circulation management, statistics (low stock < {LOW_STOCK_THRESHOLD}),")
    print("           charts (PNG in data/charts), import/export, and backup/restore.")
    pause()


def _help_shortcuts():
    print_title("SHORTCUT KEYS")
    print("  Type the option number, or the letter shown in [brackets].")
    print("  0 or b : go back / log out (main menu: exit)")
    print("  ?      : show help for the current menu")
    print(f"  {CANCEL_WORD}     : cancel the current input prompt")
    print("  Enter  : keep the current value (updates) or skip an optional field")
    pause()


# ---------------------------------------------------------------- regular user

def user_menu():
    user = _current_user()
    if user is None:
        print("  You must be logged in.")
        return
    run_menu(
        f"USER MENU - {user.name} ({user.student_id})",
        [
            ("1", "j", "Borrow book", lambda: _do_borrow(_current_user().student_id)),
            ("2", "t", "Return book", lambda: _do_return(_current_user().student_id)),
            ("3", "v", "Reserve book", lambda: _do_reserve(_current_user().student_id)),
            ("4", "q", "Query", query_menu),
        ],
        back_label="Logout",
        help_handler=show_help,
    )


def query_menu():
    run_menu(
        "QUERY",
        [
            ("1", "s", "Search books", search_books_flow),
            ("2", "b2", "Book status", book_status_flow),
            ("3", "m", "My circulation history", lambda: _show_history(_current_user().student_id)),
        ],
        help_handler=show_help,
    )


def search_books_flow():
    print_title("SEARCH BOOKS")
    print("  1. Title (fuzzy match)      2. Author (exact)      3. Category (exact)")
    print("  4. Book ID (exact)          5. Publisher (exact)")
    choice = prompt("Select search field: ")
    fields = {"1": "title", "2": "author", "3": "category", "4": "id", "5": "publisher"}
    if choice not in fields:
        print("  Invalid search field.")
        pause()
        return
    keyword = ask_text("Keyword", validate=lambda v: (len(v) <= 30, "Keyword must be at most 30 characters."))
    if keyword is None:
        return
    books = book_service.search_books(fields[choice], keyword)
    print(f"  {len(books)} book(s) found.")
    _print_books(books)
    pause()


def book_status_flow():
    book_id = _ask_book_id()
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  Book not found.")
        pause()
        return
    _print_book_details(book)
    records = book_service.get_book_circulation(book.book_id)
    print_title("CIRCULATION STATUS")
    rows = []
    for item in records:
        if int(item["BorrowState"] or 0) == 1:
            status = "Borrowed" + (" (OVERDUE)" if _due_info(item["BorrowTime"])[1] else "")
        elif int(item["BookingState"] or 0) > 0:
            status = f"Reserved (queue {item['BookingState']})"
        else:
            status = "Returned"
        rows.append([item["StudentId"], item["Name"], item["BorrowTime"], item["ReturnTime"], status])
    print_table(["Student ID", "Name", "Borrowed", "Returned", "Status"], rows)
    pause()


# ---------------------------------------------------------------- administrator

def admin_menu():
    user = _current_user()
    run_menu(
        f"ADMINISTRATOR MENU - {user.name} ({user.student_id})",
        [
            ("1", "u", "User management", user_management_menu),
            ("2", "k", "Book management", book_management_menu),
            ("3", "c", "Circulation management", circulation_menu),
            ("4", "s", "System statistics", stats_menu),
            ("5", "d", "Data management (import/export/backup)", data_menu),
            ("6", "f", "Regular user functions", user_menu),
        ],
        back_label="Logout",
        help_handler=show_help,
    )


@_admin_required
def user_management_menu():
    run_menu(
        "USER MANAGEMENT",
        [
            ("1", "l", "List all users", _list_users),
            ("2", "v", "View user", _view_user),
            ("3", "a", "Register new user", register_flow),
            ("4", "e", "Update user information", _update_user_flow),
            ("5", "p", "Change user permission", _change_permission_flow),
            ("6", "x", "Delete user", _delete_user_flow),
        ],
        help_handler=show_help,
    )


def _list_users():
    users = user_service.get_all_users()
    print_title(f"ALL USERS ({len(users)})")
    print_table(["Student ID", "Name", "Role", "Contact", "Created"],
                [[u.student_id, u.name, u.role_name, u.tel, u.create_time] for u in users])
    pause()


def _view_user():
    sid = _ask_student_id()
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
    else:
        print_title("USER DETAILS")
        print(f"  Student ID : {user.student_id}\n  Name       : {user.name}\n  Role       : {user.role_name}")
        print(f"  Contact    : {user.tel or '-'}\n  Created    : {user.create_time}\n  Updated    : {user.update_time}")
    pause()


def _update_user_flow():
    sid = _ask_student_id()
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
        pause()
        return
    name = _ask_update("Name", user.name, validator.validate_name)
    if name is _CANCEL:
        return
    password = _ask_update("New password (leave empty to keep)", "hidden", validator.validate_password)
    if password is _CANCEL:
        return
    tel = _ask_update("Contact", user.tel, validator.validate_tel, clearable=True)
    if tel is _CANCEL:
        return
    ok, message = user_service.update_user(sid, name=name, password=password, tel=tel)
    _show_result(ok, message)
    pause()


def _change_permission_flow():
    sid = _ask_student_id()
    if sid is None:
        return
    if sid == _current_user().student_id:
        print("  You cannot change your own permission level.")
        pause()
        return
    level = prompt("New role: 0 = regular user, 1 = administrator (b to cancel): ")
    if level.lower() == "b" or level.lower() == CANCEL_WORD:
        return
    if level not in ("0", "1"):
        print("  Invalid value. Use 0 or 1.")
        pause()
        return
    if not confirm_action(f"Change the permission level of '{sid}'?"):
        print("  Operation cancelled.")
        pause()
        return
    ok, message = user_service.set_permission(sid, int(level))
    _show_result(ok, message)
    pause()


def _delete_user_flow():
    sid = _ask_student_id()
    if sid is None:
        return
    if sid == _current_user().student_id:
        print("  You cannot delete the account you are logged in with.")
        pause()
        return
    if not confirm_action(f"Permanently delete user '{sid}' and their circulation records?"):
        print("  Operation cancelled.")
        pause()
        return
    ok, message = user_service.delete_user(sid)
    _show_result(ok, message)
    pause()


@_admin_required
def book_management_menu():
    run_menu(
        "BOOK MANAGEMENT",
        [
            ("1", "a", "Add book", _add_book_flow),
            ("2", "u", "Update book", _update_book_flow),
            ("3", "d", "Delete book", _delete_book_flow),
            ("4", "s", "Search books", search_books_flow),
            ("5", "v", "View book status", book_status_flow),
            ("6", "l", "List all books", _list_books),
        ],
        help_handler=show_help,
    )


def _list_books():
    books = book_service.get_all_books()
    print_title(f"ALL BOOKS ({len(books)})")
    _print_books(books)
    pause()


def _add_book_flow():
    print_title("ADD BOOK")
    name = ask_text("Title", validate=validator.validate_book_name)
    if name is None:
        return
    book_id = ask_text("Book ID (ISBN recommended)", validate=validator.validate_book_id)
    if book_id is None:
        return
    author = ask_text("Author", validate=validator.validate_author)
    if author is None:
        return
    category = ask_text("Category", validate=validator.validate_category, optional=True)
    if category is None:
        return
    publisher = ask_text("Publisher", validate=validator.validate_publisher, optional=True)
    if publisher is None:
        return
    publish_time = ask_text("Publication date (YYYY-MM-DD)", validate=validator.validate_optional_date, optional=True)
    if publish_time is None:
        return
    stock = ask_text("Stock quantity", validate=validator.validate_stock)
    if stock is None:
        return
    ok, message = book_service.add_book(name, book_id, author, category or None,
                                        publisher or None, publish_time or None, int(stock))
    _show_result(ok, message)
    pause()


def _update_book_flow():
    book_id = _ask_book_id()
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  Book not found.")
        pause()
        return
    _print_book_details(book)
    print("  Update the fields below. Enter keeps the current value.")
    fields = {}
    steps = [
        ("book_name", "Title", validator.validate_book_name, False, book.book_name),
        ("author", "Author", validator.validate_author, False, book.author),
        ("category", "Category", validator.validate_category, True, book.category),
        ("publisher", "Publisher", validator.validate_publisher, True, book.publisher),
        ("publish_time", "Publication date", validator.validate_optional_date, True, book.publish_time),
        ("num_storage", "Stock quantity", validator.validate_stock, False, book.num_storage),
    ]
    for key, label, check, clearable, current in steps:
        value = _ask_update(label, current, check, clearable)
        if value is _CANCEL:
            print("  Update cancelled.")
            pause()
            return
        if value is not None:
            fields[key] = value
    stock = int(fields.pop("num_storage")) if "num_storage" in fields else None
    ok, message = book_service.update_book(
        book_id,
        book_name=fields.get("book_name"),
        auth=fields.get("author"),
        category=fields.get("category"),
        publisher=fields.get("publisher"),
        publish_time=fields.get("publish_time"),
        num_storage=stock,
    )
    _show_result(ok, message)
    pause()


def _delete_book_flow():
    book_id = _ask_book_id()
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  Book not found.")
        pause()
        return
    _print_book_details(book)
    if not confirm_action(f"Permanently delete '{book.book_name}' (ID: {book.book_id})?"):
        print("  Operation cancelled.")
        pause()
        return
    ok, message = book_service.delete_book(book.book_id)
    _show_result(ok, message)
    pause()


@_admin_required
def circulation_menu():
    run_menu(
        "CIRCULATION MANAGEMENT",
        [
            ("1", "b", "Borrow book for a student", _admin_borrow),
            ("2", "r", "Return book for a student", _admin_return),
            ("3", "v", "Reserve book for a student", _admin_reserve),
            ("4", "a", "View active loans", _view_active_loans),
            ("5", "q", "View reservation queues", _view_reservations),
        ],
        help_handler=show_help,
    )


def _admin_borrow():
    sid = _ask_student_id()
    if sid is not None:
        _do_borrow(sid)


def _admin_return():
    sid = _ask_student_id()
    if sid is not None:
        _do_return(sid)


def _admin_reserve():
    sid = _ask_student_id()
    if sid is not None:
        _do_reserve(sid)


def _view_active_loans():
    loans = borrow_service.get_all_active_loans()
    print_title(f"ACTIVE LOANS ({len(loans)})")
    _print_loans(loans)
    pause()


def _view_reservations():
    items = borrow_service.get_all_reservations()
    print_title(f"RESERVATION QUEUES ({len(items)})")
    print_table(["Book ID", "Title", "Position", "Student ID", "Name"],
                [[r["BookId"], r["BookName"], r["BookingState"], r["StudentId"], r["Name"]] for r in items])
    pause()


@_admin_required
def stats_menu():
    run_menu(
        "SYSTEM STATISTICS",
        [
            ("1", "o", "Overview (totals, loans, reservations)", _stats_overview),
            ("2", "w", f"Low stock books (stock < {LOW_STOCK_THRESHOLD})", _stats_low_stock),
            ("3", "f", "Circulation frequency ranking", _stats_frequency),
            ("4", "g", "Generate statistical charts (PNG)", _stats_charts),
        ],
        help_handler=show_help,
    )


def _stats_overview():
    s = stats_service.get_summary()
    print_title("OVERVIEW")
    print(f"  Total books        : {s['total_books']}")
    print(f"  Total users        : {s['total_users']}")
    print(f"  Current loans      : {s['active_loans']}")
    print(f"  Current reservations: {s['reservations']}")
    print(f"  Total stock copies : {s['total_stock']}")
    print(f"  Available copies   : {s['available_copies']}")
    pause()


def _stats_low_stock():
    rows = stats_service.get_low_stock_books()
    print_title(f"LOW STOCK BOOKS (stock < {LOW_STOCK_THRESHOLD})")
    print_table(["Book ID", "Title", "Current stock"],
                [[r["BookId"], r["BookName"], r["NumStorage"]] for r in rows])
    pause()


def _stats_frequency():
    ranking = stats_service.get_circulation_frequency()
    print_title("CIRCULATION FREQUENCY (sorted)")
    print_table(["Rank", "Title", "Times circulated"],
                [[index, name, count] for index, (name, count) in enumerate(ranking, start=1)])
    pause()


def _stats_charts():
    paths = stats_service.generate_charts()
    print_title("STATISTICAL CHARTS")
    if not paths:
        print("  No chart was generated (no data, or matplotlib is not installed).")
    for path in paths:
        print(f"  Saved: {path}")
    pause()


@_admin_required
def data_menu():
    run_menu(
        "DATA MANAGEMENT",
        [
            ("1", "u", "Export users to CSV", _export_users),
            ("2", "k", "Export books to JSON", _export_books),
            ("3", "i", "Import users (JSON/CSV)", _import_users),
            ("4", "m", "Import books (JSON/CSV)", _import_books),
            ("5", "b", "Back up database now", _backup_now),
            ("6", "r", "Restore database from backup", _restore_backup),
            ("7", "l", "List backup files", _list_backups),
        ],
        help_handler=show_help,
    )


def _export_users():
    path = import_export_service.export_users_csv()
    _show_result(path is not None, f"Users exported to {path}" if path else "Export failed. See the log for details.")
    pause()


def _export_books():
    path = import_export_service.export_books_json()
    _show_result(path is not None, f"Books exported to {path}" if path else "Export failed. See the log for details.")
    pause()


def _ask_file_path():
    return ask_text("File path (.json or .csv)", validate=lambda v: (
        len(v) <= 260, "File path is too long."))


def _import_users():
    path = _ask_file_path()
    if path is None:
        return
    ok, message = import_export_service.import_users(path)
    _show_result(ok, message)
    pause()


def _import_books():
    path = _ask_file_path()
    if path is None:
        return
    ok, message = import_export_service.import_books(path)
    _show_result(ok, message)
    pause()


def _backup_now():
    path = backup_service.backup_database()
    _show_result(path is not None, f"Backup created: {path}" if path else "Backup failed. See the log for details.")
    pause()


def _list_backups():
    backups = backup_service.list_backups()
    print_title("BACKUP FILES")
    print_table(["File"], [[b] for b in backups])
    pause()


def _restore_backup():
    _list_backups_quiet = backup_service.list_backups()
    print_title("RESTORE DATABASE")
    if not _list_backups_quiet:
        print("  No backup files found in data/backup.")
        pause()
        return
    for index, item in enumerate(_list_backups_quiet, start=1):
        print(f"  {index}. {item}")
    path = ask_text("Full path of the backup file to restore", validate=lambda v: (True, ""))
    if path is None:
        return
    if not confirm_action("Restoring overwrites the current database (a safety backup is made first)."):
        print("  Operation cancelled.")
        pause()
        return
    ok = backup_service.restore_database(path)
    _show_result(ok, "Database restored successfully." if ok else "Restore failed. See the log for details.")
    pause()
