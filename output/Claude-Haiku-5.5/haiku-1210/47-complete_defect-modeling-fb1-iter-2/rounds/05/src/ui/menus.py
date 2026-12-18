"""Command-line menus for main, regular user and administrator roles."""
import functools
import sys

from config.database_mode import db_mode_manager
from config.settings import (APP_NAME, APP_VERSION, FILE_PATHS, LOAN_PERIOD_DAYS,
                             LOW_STOCK_THRESHOLD, MAX_BORROW_LIMIT)
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_service import data_service
from services.user_service import user_service
from ui import help_text as H
from ui.console import (ExitApplication, Menu, MenuItem, ask_text, confirm,
                        print_table)
from utils.backup import backup_manager
from utils.chart_generator import chart_generator
from utils.database import db_manager
from utils.logger import log_operation
from utils.validators import validator


def _report(ok, message):
    print(("\n  [SUCCESS] " if ok else "\n  [FAILED] ") + message)


def _login_only(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_logged_in():
            print("  Access denied: please log in first.")
            return None
        return func(*args, **kwargs)
    return wrapper


def _admin_only(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_admin():
            print("  Access denied: administrator privileges are required.")
            log_operation("ACCESS_DENIED", auth_service.actor_id(), f"function={func.__name__}")
            return None
        return func(*args, **kwargs)
    return wrapper


def _not_logged_in():
    return not auth_service.is_logged_in()


def _print_books(books):
    print_table(
        ["Book ID", "Title", "Author", "Category", "Publisher", "Published", "Stock", "Available", "Reserved"],
        [[b.bookId, b.bookName, b.author, b.category or "-", b.publisher or "-", b.publishTime or "-",
          b.numStorage, b.numCanBorrow, b.numBookinged] for b in books],
    )
    print(f"  {len(books)} book(s) listed.")


def _print_loans(loans):
    print_table(
        ["Student ID", "Name", "Book ID", "Title", "Borrowed", "Due", "Status"],
        [[l["StudentId"], l["UserName"], l["BookId"], l["BookName"], l["BorrowTime"], l["dueDate"],
          "OVERDUE" if l["overdue"] else "On loan"] for l in loans],
    )


# ---------------------------------------------------------------- main menu

def handle_login():
    sid = ask_text("Student ID", validator.validate_student_id)
    pwd = ask_text("Password", validator.validate_password, secret=True)
    ok, msg = auth_service.login(sid, pwd)
    print("  " + msg)
    if not ok:
        return None
    try:
        if auth_service.is_admin():
            run_admin_menu()
        else:
            run_user_menu()
    finally:
        if auth_service.is_logged_in():
            auth_service.logout()
    return None


def handle_register():
    print("\n  Enter your details (type /cancel at any prompt to abort).")
    sid = ask_text("Student ID (letters/digits, max 20)", validator.validate_student_id)
    name = ask_text("Name (1-20 characters)", validator.validate_name)
    pwd = ask_text("Password", validator.validate_password, secret=True)
    confirm_pwd = ask_text("Confirm password", secret=True)
    if confirm_pwd != pwd:
        _report(False, "Passwords do not match.")
        return None
    tel = ask_text("Contact phone or email (optional)", validator.validate_tel, allow_empty=True)
    ok, msg = user_service.register_user(sid, name, pwd, tel)
    _report(ok, msg)
    return None


def show_system_info():
    print(f"  Application   : {APP_NAME} v{APP_VERSION}")
    print(f"  Python        : {sys.version.split()[0]}")
    print(f"  Database mode : {db_mode_manager.get_mode()}")
    print(f"  Database file : {db_manager.db_path}")
    print(f"  Connection    : {'OK' if db_manager.test_connection() else 'FAILED'}")
    try:
        for table in ("user", "book", "user_book"):
            print(f"  Rows in {table:<9}: {db_manager.scalar(f'SELECT COUNT(*) AS c FROM {table}')}")
    except Exception:
        print("  Row counts    : unavailable (database error)")
    print(f"  Loan rules    : up to {MAX_BORROW_LIMIT} books, {LOAN_PERIOD_DAYS} days per loan")
    print(f"  Log file      : {FILE_PATHS['log_file']}")
    print(f"  Chart folder  : {FILE_PATHS['chart_dir']}")
    print(f"  Backup folder : {FILE_PATHS['backup_dir']}")
    user = auth_service.current_user
    print(f"  Logged in as  : {user.studentId if user else 'nobody'}")
    return None


def run_help_menu():
    menu = Menu("HELP", [
        MenuItem("1", "Input format instructions", lambda: print(H.INPUT_FORMAT_HELP), pause=True),
        MenuItem("2", "Function descriptions", lambda: print(H.FUNCTION_HELP), pause=True),
        MenuItem("3", "Shortcut keys", lambda: print(H.SHORTCUT_HELP), pause=True),
    ], help_text=H.MAIN_HELP)
    menu.run()
    return None


def exit_system():
    if confirm("Are you sure you want to exit the system?"):
        raise ExitApplication()
    return None


def run_main_menu():
    menu = Menu(f"MAIN MENU - {APP_NAME} v{APP_VERSION}", [
        MenuItem("1", "Login", handle_login, shortcut="l", pause=False),
        MenuItem("2", "Register a new account", handle_register, shortcut="r"),
        MenuItem("3", "System information", show_system_info, shortcut="i"),
        MenuItem("4", "Help", run_help_menu, pause=False),
        MenuItem("5", "Exit system", exit_system, shortcut="x", pause=False),
    ], help_text=H.MAIN_HELP, is_root=True)
    menu.run()


# ---------------------------------------------------------------- shared circulation actions

@_login_only
def handle_borrow():
    user = auth_service.current_user
    bid = ask_text("Book ID", validator.validate_book_id)
    ok, msg = borrow_service.borrow_book(user.studentId, bid)
    _report(ok, msg)
    return None


@_login_only
def handle_return():
    user = auth_service.current_user
    bid = ask_text("Book ID to return", validator.validate_book_id)
    ok, msg = borrow_service.return_book(user.studentId, bid)
    _report(ok, msg)
    return None


@_login_only
def handle_reserve():
    user = auth_service.current_user
    bid = ask_text("Book ID to reserve", validator.validate_book_id)
    ok, msg = borrow_service.reserve_book(user.studentId, bid)
    _report(ok, msg)
    return None


@_login_only
def handle_my_records():
    user = auth_service.current_user
    data = borrow_service.get_user_circulation(user.studentId)
    print("\n  Currently borrowed:")
    print_table(["Book ID", "Title", "Borrowed", "Due", "Status"],
                [[r["BookId"], r["BookName"], r["BorrowTime"], r["dueDate"],
                  "OVERDUE" if r["overdue"] else "On loan"] for r in data["current"]])
    print("\n  Reservations (queue):")
    print_table(["Queue No.", "Book ID", "Title", "Reserved On"],
                [[r["BookingState"], r["BookId"], r["BookName"], r["BorrowTime"]]
                 for r in data["reservations"]])
    print("\n  History (returned books):")
    print_table(["Book ID", "Title", "Borrowed", "Returned"],
                [[r["BookId"], r["BookName"], r["BorrowTime"], r["ReturnTime"] or "-"]
                 for r in data["history"]])
    return None


SEARCH_FIELDS = {
    "1": ("title", "Title (fuzzy match)"),
    "2": ("author", "Author (exact match)"),
    "3": ("category", "Category"),
    "4": ("book_id", "Book ID (exact match)"),
    "5": ("publisher", "Publisher"),
    "6": (None, "All books"),
}


@_login_only
def handle_search_books():
    print("\n  Search fields:")
    for key, (_, label) in SEARCH_FIELDS.items():
        print(f"    [{key}] {label}")
    choice = ask_text("Select a search field (1-6)",
                      lambda v: (v in SEARCH_FIELDS, "Enter a number from 1 to 6."))
    field, _label = SEARCH_FIELDS[choice]
    criteria = {}
    if field is not None:
        criteria[field] = ask_text("Keyword", validator.validate_keyword)
    _print_books(book_service.search_books(**criteria))
    return None


@_login_only
def handle_book_status():
    bid = ask_text("Book ID", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        _report(False, "Book not found.")
        return None
    print(f"\n  Title      : {book.bookName}")
    print(f"  Book ID    : {book.bookId}")
    print(f"  Author     : {book.author}")
    print(f"  Category   : {book.category or '-'}")
    print(f"  Publisher  : {book.publisher or '-'}")
    print(f"  Published  : {book.publishTime or '-'}")
    print(f"  Stock      : {book.numStorage}")
    print(f"  Available  : {book.numCanBorrow}")
    print(f"  Reserved   : {book.numBookinged}")
    circulation = borrow_service.get_book_circulation(book.bookId)
    print("\n  Current loans:")
    _print_loans(circulation["loans"])
    print("\n  Reservation queue:")
    print_table(["Queue No.", "Student ID", "Name", "Reserved On"],
                [[r["BookingState"], r["StudentId"], r["UserName"], r["BorrowTime"]]
                 for r in circulation["reservations"]])
    return None


@_login_only
def handle_update_contact():
    user = auth_service.current_user
    tel = ask_text("New contact (phone or email)", validator.validate_tel, allow_empty=True)
    if tel is None:
        print("  No change made.")
        return None
    ok, msg = user_service.update_user(user.studentId, tel=tel)
    if ok:
        auth_service.refresh_current_user()
    _report(ok, msg)
    return None


@_login_only
def handle_change_password():
    user = auth_service.current_user
    pwd = ask_text("New password", validator.validate_password, secret=True)
    if ask_text("Confirm new password", secret=True) != pwd:
        _report(False, "Passwords do not match.")
        return None
    ok, msg = user_service.update_user(user.studentId, password=pwd)
    _report(ok, msg)
    return None


def handle_logout():
    auth_service.logout()
    print("  You have been logged out.")
    return True


def run_user_menu():
    if not auth_service.is_logged_in():
        print("  Access denied: please log in first.")
        return None
    name = auth_service.current_user.name
    menu = Menu(f"USER MENU - Welcome, {name}", [
        MenuItem("1", "Borrow a book", handle_borrow, shortcut="b"),
        MenuItem("2", "Return a book", handle_return, shortcut="t"),
        MenuItem("3", "Reserve an out-of-stock book", handle_reserve, shortcut="v"),
        MenuItem("4", "My circulation records", handle_my_records, shortcut="m"),
        MenuItem("5", "Search books", handle_search_books, shortcut="s"),
        MenuItem("6", "Book status and circulation", handle_book_status, shortcut="d"),
        MenuItem("7", "Update my contact information", handle_update_contact, shortcut="c"),
        MenuItem("8", "Change my password", handle_change_password, shortcut="p"),
        MenuItem("9", "Logout", handle_logout, shortcut="o", pause=False),
    ], help_text=H.USER_HELP, stop_when=_not_logged_in)
    menu.run()
    return None


# ---------------------------------------------------------------- administrator: users

@_admin_only
def handle_list_users():
    users = user_service.get_all_users()
    print_table(["Student ID", "Name", "Role", "Contact", "Created"],
                [[u.studentId, u.name, "Admin" if u.is_admin else "User", u.tel or "-",
                  u.createTime or "-"] for u in users])
    print(f"  {len(users)} user(s) listed.")
    return None


@_admin_only
def handle_register_user():
    return handle_register()


@_admin_only
def handle_view_user():
    sid = ask_text("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        _report(False, "User not found.")
        return None
    print(f"\n  Student ID : {user.studentId}")
    print(f"  Name       : {user.name}")
    print(f"  Role       : {'Administrator' if user.is_admin else 'Regular user'}")
    print(f"  Contact    : {user.tel or '-'}")
    print(f"  Created    : {user.createTime or '-'}")
    print(f"  Updated    : {user.updateTime or '-'}")
    print(f"  Books on loan: {user_service.get_active_loan_count(user.studentId)}")
    return None


@_admin_only
def handle_admin_update_user():
    sid = ask_text("Student ID to update", validator.validate_student_id)
    if user_service.get_user_by_id(sid) is None:
        _report(False, "User not found.")
        return None
    print("  Press Enter to keep the current value.")
    name = ask_text("New name", validator.validate_name, allow_empty=True)
    tel = ask_text("New contact", validator.validate_tel, allow_empty=True)
    pwd = ask_text("New password", validator.validate_password, allow_empty=True, secret=True)
    if name is None and tel is None and pwd is None:
        print("  No changes made.")
        return None
    ok, msg = user_service.update_user(sid, name=name, password=pwd, tel=tel)
    if ok and auth_service.current_user and auth_service.current_user.studentId == sid:
        auth_service.refresh_current_user()
    _report(ok, msg)
    return None


@_admin_only
def handle_delete_user():
    sid = ask_text("Student ID to delete", validator.validate_student_id)
    if sid == auth_service.actor_id():
        _report(False, "You cannot delete the account you are logged in with.")
        return None
    user = user_service.get_user_by_id(sid)
    if user is None:
        _report(False, "User not found.")
        return None
    if not confirm(f"Delete user '{user.name}' ({sid}) and all of their circulation records?"):
        print("  Deletion cancelled.")
        return None
    ok, msg = user_service.delete_user(sid)
    _report(ok, msg)
    return None


@_admin_only
def handle_change_role():
    sid = ask_text("Student ID", validator.validate_student_id)
    if sid == auth_service.actor_id():
        _report(False, "You cannot change the role of your own account.")
        return None
    user = user_service.get_user_by_id(sid)
    if user is None:
        _report(False, "User not found.")
        return None
    target = not user.is_admin
    action = "grant administrator rights to" if target else "revoke administrator rights from"
    if not confirm(f"Do you want to {action} {user.name} ({sid})?"):
        print("  Change cancelled.")
        return None
    ok, msg = user_service.set_user_role(sid, target)
    _report(ok, msg)
    return None


@_admin_only
def run_user_management_menu():
    menu = Menu("USER MANAGEMENT", [
        MenuItem("1", "List all users", handle_list_users, shortcut="l"),
        MenuItem("2", "Register a new user", handle_register_user, shortcut="n"),
        MenuItem("3", "View user details", handle_view_user, shortcut="v"),
        MenuItem("4", "Update user information", handle_admin_update_user, shortcut="e"),
        MenuItem("5", "Delete user", handle_delete_user, shortcut="x"),
        MenuItem("6", "Grant or revoke administrator rights", handle_change_role, shortcut="p"),
    ], help_text=H.USER_MGMT_HELP, stop_when=_not_logged_in)
    menu.run()
    return None


# ---------------------------------------------------------------- administrator: books

@_admin_only
def handle_add_book():
    print("\n  Enter the book details (type /cancel at any prompt to abort).")
    name = ask_text("Book title (1-30 characters)", validator.validate_book_name)
    bid = ask_text("Book ID (ISBN recommended, 1-30 characters)", validator.validate_book_id)
    author = ask_text("Author (1-20 characters)", validator.validate_author)
    category = ask_text("Category (optional, 1-10 characters)", validator.validate_category, allow_empty=True)
    publisher = ask_text("Publisher (optional, 1-30 characters)", validator.validate_publisher, allow_empty=True)
    publish_time = ask_text("Publication date (optional, YYYY-MM-DD)",
                            validator.validate_optional_date, allow_empty=True)
    stock = ask_text("Stock quantity (non-negative integer)", validator.validate_quantity)
    ok, msg = book_service.add_book(name, bid, author, category, publisher, publish_time, int(stock))
    _report(ok, msg)
    return None


@_admin_only
def handle_list_books():
    _print_books(book_service.get_all_books())
    return None


@_admin_only
def handle_admin_search_books():
    return handle_search_books()


@_admin_only
def handle_update_book():
    bid = ask_text("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        _report(False, "Book not found.")
        return None
    print("  Press Enter to keep the current value.")
    fields = [
        ("book_name", "Title", validator.validate_book_name, book.bookName),
        ("author", "Author", validator.validate_author, book.author),
        ("category", "Category", validator.validate_category, book.category),
        ("publisher", "Publisher", validator.validate_publisher, book.publisher),
        ("publish_time", "Publication date (YYYY-MM-DD)", validator.validate_optional_date, book.publishTime),
        ("num_storage", "Stock quantity", validator.validate_quantity, book.numStorage),
    ]
    changes = {}
    for key, label, check, current in fields:
        shown = "-" if current in (None, "") else current
        value = ask_text(f"{label} [{shown}]", check, allow_empty=True)
        if value is not None:
            changes[key] = value
    if not changes:
        print("  No changes made.")
        return None
    ok, msg = book_service.update_book(book.bookId, **changes)
    _report(ok, msg)
    return None


@_admin_only
def handle_delete_book():
    bid = ask_text("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        _report(False, "Book not found.")
        return None
    if not confirm(f"Delete book '{book.bookName}' ({bid}) and its reservation records?"):
        print("  Deletion cancelled.")
        return None
    ok, msg = book_service.delete_book(bid)
    _report(ok, msg)
    return None


@_admin_only
def handle_low_stock():
    books = book_service.get_low_stock_books(LOW_STOCK_THRESHOLD)
    print_table(["Book Title", "Book ID", "Stock"],
                [[b.bookName, b.bookId, b.numStorage] for b in books])
    print(f"  {len(books)} book(s) below the stock threshold of {LOW_STOCK_THRESHOLD}.")
    return None


@_admin_only
def run_book_management_menu():
    menu = Menu("BOOK MANAGEMENT", [
        MenuItem("1", "Add a book", handle_add_book, shortcut="a"),
        MenuItem("2", "List all books", handle_list_books, shortcut="l"),
        MenuItem("3", "Search books", handle_admin_search_books, shortcut="s"),
        MenuItem("4", "Update book information", handle_update_book, shortcut="e"),
        MenuItem("5", "Delete a book", handle_delete_book, shortcut="x"),
        MenuItem("6", "Book status and circulation", handle_book_status, shortcut="d"),
        MenuItem("7", "Low-stock books", handle_low_stock, shortcut="w"),
    ], help_text=H.BOOK_HELP, stop_when=_not_logged_in)
    menu.run()
    return None


# ---------------------------------------------------------------- administrator: circulation

@_admin_only
def handle_active_loans():
    loans = borrow_service.get_all_active_loans()
    _print_loans(loans)
    print(f"  {len(loans)} active loan(s).")
    return None


@_admin_only
def handle_overdue_loans():
    loans = borrow_service.get_overdue_loans()
    _print_loans(loans)
    print(f"  {len(loans)} overdue loan(s).")
    return None


@_admin_only
def handle_reservation_queue():
    bid = ask_text("Book ID", validator.validate_book_id)
    queue = borrow_service.get_reservation_queue(bid)
    print_table(["Queue No.", "Student ID", "Name", "Reserved On"],
                [[q["BookingState"], q["StudentId"], q["UserName"], q["BorrowTime"]] for q in queue])
    return None


@_admin_only
def handle_frequency():
    rows = borrow_service.get_circulation_frequency()
    print_table(["Rank", "Book Title", "Book ID", "Circulation count"],
                [[i, r["bookName"], r["bookId"], r["times"]] for i, r in enumerate(rows, start=1)])
    return None


@_admin_only
def run_circulation_menu():
    menu = Menu("CIRCULATION MANAGEMENT", [
        MenuItem("1", "View active loans", handle_active_loans, shortcut="l"),
        MenuItem("2", "View overdue loans", handle_overdue_loans, shortcut="o"),
        MenuItem("3", "View reservation queue for a book", handle_reservation_queue, shortcut="q"),
        MenuItem("4", "Circulation frequency ranking", handle_frequency, shortcut="f"),
    ], help_text=H.CIRCULATION_HELP, stop_when=_not_logged_in)
    menu.run()
    return None


# ---------------------------------------------------------------- administrator: statistics

@_admin_only
def handle_statistics():
    print(f"\n  Total books       : {book_service.count_books()}")
    print(f"  Total users       : {user_service.count_users()}")
    print(f"  Current loans     : {borrow_service.count_active_loans()}")
    print(f"  Pending reservations: {borrow_service.count_pending_reservations()}")
    low = book_service.get_low_stock_books(LOW_STOCK_THRESHOLD)
    print(f"\n  Books with insufficient stock (fewer than {LOW_STOCK_THRESHOLD} copies):")
    print_table(["Book Title", "Stock"], [[b.bookName, b.numStorage] for b in low])
    print("\n  Circulation frequency (most circulated first):")
    rows = borrow_service.get_circulation_frequency()
    print_table(["Book Title", "Circulation count"], [[r["bookName"], r["times"]] for r in rows])
    return None


# ---------------------------------------------------------------- administrator: data

@_admin_only
def handle_export_users():
    path = ask_text("Output file path (optional, blank for default)", allow_empty=True)
    ok, msg = data_service.export_users_csv(path)
    _report(ok, msg)
    return None


@_admin_only
def handle_export_books():
    path = ask_text("Output file path (optional, blank for default)", allow_empty=True)
    ok, msg = data_service.export_books_json(path)
    _report(ok, msg)
    return None


@_admin_only
def handle_import():
    path = ask_text("Path to a JSON or CSV file")
    ok, msg = data_service.import_file(path)
    _report(ok, msg)
    return None


@_admin_only
def handle_backup():
    path = backup_manager.create_backup()
    _report(path is not None, f"Backup saved to {path}" if path else "Backup failed. See the log for details.")
    return None


@_admin_only
def handle_restore():
    backups = backup_manager.list_backups()
    if backups:
        print("\n  Available backups:")
        for index, path in enumerate(backups, start=1):
            print(f"    [{index}] {path}")
    else:
        print(f"  No backup files found in {FILE_PATHS['backup_dir']}.")
    entry = ask_text("Backup number or file path")
    if entry.isdigit() and 1 <= int(entry) <= len(backups):
        entry = backups[int(entry) - 1]
    if not confirm("Restoring overwrites the current database. Continue?"):
        print("  Restore cancelled.")
        return None
    ok = backup_manager.restore_backup(entry)
    _report(ok, "Database restored successfully." if ok else "Restore failed. Check the file and the log.")
    return None


@_admin_only
def handle_list_backups():
    backups = backup_manager.list_backups()
    print_table(["#", "Backup file"], [[i, p] for i, p in enumerate(backups, start=1)])
    return None


@_admin_only
def handle_charts():
    paths = chart_generator.generate_statistics_charts()
    if paths:
        for path in paths:
            print(f"  Chart saved: {path}")
        _report(True, f"{len(paths)} chart(s) generated.")
    else:
        _report(False, "No charts were generated (no data, or matplotlib is unavailable).")
    return None


@_admin_only
def run_data_menu():
    menu = Menu("DATA MANAGEMENT", [
        MenuItem("1", "Export users (CSV)", handle_export_users, shortcut="u"),
        MenuItem("2", "Export books (JSON)", handle_export_books, shortcut="j"),
        MenuItem("3", "Import data file (JSON/CSV)", handle_import, shortcut="i"),
        MenuItem("4", "Create database backup", handle_backup, shortcut="b"),
        MenuItem("5", "Restore from backup", handle_restore, shortcut="r"),
        MenuItem("6", "List backups", handle_list_backups, shortcut="l"),
        MenuItem("7", "Generate statistical charts (PNG)", handle_charts, shortcut="c"),
    ], help_text=H.DATA_HELP, stop_when=_not_logged_in)
    menu.run()
    return None


# ---------------------------------------------------------------- administrator root

@_admin_only
def run_admin_menu():
    name = auth_service.current_user.name
    menu = Menu(f"ADMINISTRATOR MENU - {name}", [
        MenuItem("1", "User management", run_user_management_menu, shortcut="u", pause=False),
        MenuItem("2", "Book management", run_book_management_menu, shortcut="b", pause=False),
        MenuItem("3", "Circulation management", run_circulation_menu, shortcut="c", pause=False),
        MenuItem("4", "System statistics", handle_statistics, shortcut="s"),
        MenuItem("5", "Data import/export and backup", run_data_menu, shortcut="d", pause=False),
        MenuItem("6", "Regular user functions", run_user_menu, shortcut="r", pause=False),
        MenuItem("7", "Logout", handle_logout, shortcut="o", pause=False),
    ], help_text=H.ADMIN_HELP, stop_when=_not_logged_in)
    menu.run()
    return None
