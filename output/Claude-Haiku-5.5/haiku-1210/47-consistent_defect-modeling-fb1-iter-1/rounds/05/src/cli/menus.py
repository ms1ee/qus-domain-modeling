"""Command-line menus. Permission checks happen here before calling service methods."""
import os

from cli.console import (CANCEL_TOKEN, ask, ask_password, ask_validated, confirm, print_section,
                         print_table, run_menu)
from config.database_mode import db_mode_manager
from config.settings import (APP_NAME, APP_VERSION, BACKUP_INTERVAL_SECONDS, FILE_PATHS,
                             LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD, MAX_BORROW_ADMIN,
                             MAX_BORROW_REGULAR, MAX_COPIES_PER_BOOK)
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_service import auto_backup_scheduler, data_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import db_manager, describe_tables
from utils.validators import validator

MAIN_HELP = """Main menu help:
  - Enter a number or the shortcut key shown in brackets.
  - '?' shows help for the current menu; '0' or 'b' goes back.
  - At any input prompt type '!' to cancel the operation.
  - Student IDs: 1-20 letters/digits. Passwords: 6-40 characters.
  - Default administrator: student ID 'admin' (change the password after first login)."""

BOOK_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"),
                ("Category", "Category"), ("Publisher", "Publisher"), ("PublishTime", "Pub. Date"),
                ("NumStorage", "Stock"), ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved")]
USER_COLUMNS = [("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"), ("tel", "Contact")]
LOAN_COLUMNS = [("StudentId", "Student ID"), ("BookId", "Book ID"), ("BookName", "Title"),
                ("BorrowTime", "Borrowed"), ("DueDate", "Due"), ("Status", "Status")]


def _report(result):
    ok, message = result
    print(("  [OK] " if ok else "  [Error] ") + message)


def _me():
    return auth_service.current_user["StudentId"]


def _show_book(book):
    if not book:
        print("  Book not found.")
        return
    print_section("Book details")
    fields = [("Title", "BookName"), ("Book ID", "BookId"), ("Author", "Auth"), ("Category", "Category"),
              ("Publisher", "Publisher"), ("Publication date", "PublishTime"), ("Stock", "NumStorage"),
              ("Available", "NumCanBorrow"), ("Reservations", "NumBookinged")]
    for label, key in fields:
        value = book.get(key)
        print(f"  {label:<18}: {'-' if value in (None, '') else value}")


def _choose_format(default):
    choice = ask(f"Format: 1) CSV  2) JSON  (Enter = {default.upper()})")
    if choice is None:
        return None
    if choice == "":
        return default
    mapping = {"1": "csv", "2": "json"}
    if choice not in mapping:
        print("  Invalid format choice.")
        return None
    return mapping[choice]


def _ask_new_password():
    while True:
        pwd = ask_password("Password (6-40 characters, '!' alone cancels)")
        if pwd == CANCEL_TOKEN:
            return None
        ok, err = validator.validate_password(pwd)
        if not ok:
            print(f"  Invalid input: {err}")
            continue
        if ask_password("Confirm password") != pwd:
            print("  Passwords do not match. Try again.")
            continue
        return pwd


def _collect_registration():
    sid = ask_validated("Student ID (letters/digits, max 20)", validator.validate_student_id)
    if sid is None:
        return None
    name = ask_validated("Name", validator.validate_name)
    if name is None:
        return None
    pwd = _ask_new_password()
    if pwd is None:
        return None
    tel = ask_validated("Contact (phone or e-mail)", validator.validate_tel, optional=True)
    if tel is None:
        return None
    return sid, name, pwd, tel


# ---------------- main / registration / login ----------------

def register_flow():
    print_section("User registration")
    data = _collect_registration()
    if data is None:
        print("  Registration cancelled.")
        return False
    sid, name, pwd, tel = data
    _report(user_service.register_user(sid, name, pwd, tel or None))
    return False


def login_flow():
    print_section("User login")
    sid = ask_validated("Student ID", validator.validate_student_id)
    if sid is None:
        return False
    pwd = ask_password("Password")
    ok, message = auth_service.login(sid, pwd)
    print("  " + message)
    if not ok:
        return False
    try:
        if auth_service.is_admin():
            admin_menu()
        else:
            user_menu()
    finally:
        auth_service.logout()
    print("  You have been logged out.")
    return False


def system_info():
    print_section("System information")
    print(f"  Application     : {APP_NAME} v{APP_VERSION}")
    print(f"  Database mode   : {db_mode_manager.current_mode}")
    print(f"  Database file   : {db_manager.db_path}")
    connected = db_manager.test_connection()
    print(f"  Connection      : {'OK' if connected else 'FAILED'}")
    if connected:
        try:
            description = describe_tables()
            for table, columns in description.items():
                names = ", ".join(f"{c['name']} {c['type']}" for c in columns)
                print(f"  Table {table:<10}: {names}")
            print(f"  Users / books   : {user_service.count_users()} / {book_service.count_books()}")
        except Exception as exc:
            print(f"  Table details unavailable: {exc}")
    print(f"  Logs            : {FILE_PATHS['operation_log']}, {FILE_PATHS['system_log']}")
    print(f"  Backups         : {FILE_PATHS['backup_dir']}")
    return False


def run_main_menu():
    run_menu(f"{APP_NAME} - Main Menu", [
        ("1", "l", "User login", login_flow),
        ("2", "r", "User registration", register_flow),
        ("3", "i", "System information", system_info),
        ("4", "h", "Help", help_menu),
        ("5", "q", "Exit system", lambda: True),
    ], MAIN_HELP, back_label="Exit system")


# ---------------- help ----------------

def show_input_help():
    print_section("Input format instructions")
    print("  Student ID : 1-20 letters or digits, no spaces or symbols.")
    print("  Password   : 6-40 characters (stored as an MD5 hash).")
    print("  Name       : 1-20 characters; Chinese or English letters, spaces, . ' -")
    print("  Contact    : optional; phone digits (+ - ( ) allowed) or an e-mail address.")
    print("  Book ID    : 1-30 letters, digits, '-', '_' or '.' (ISBN recommended).")
    print("  Title      : 1-30 characters; Author 1-20; Category 1-10; Publisher 1-30.")
    print("  Date       : YYYY-MM-DD (must be a real calendar date); optional for books.")
    print("  Stock      : non-negative whole number.")
    return False


def show_function_help():
    print_section("Function descriptions")
    print(f"  Borrow     : up to {MAX_BORROW_REGULAR} books for regular users, {MAX_BORROW_ADMIN} for admins;")
    print(f"               at most {MAX_COPIES_PER_BOOK} copies of the same book; loan period {LOAN_PERIOD_DAYS} days.")
    print("  Return     : returns one active loan of a book and restores stock.")
    print("  Reserve    : joins the queue when no copy is free (one per book, up to stock quantity).")
    print("  Search     : fuzzy title search plus exact author/category/book ID/publisher filters.")
    print("  Statistics : totals, low-stock books (< 5 copies), circulation ranking, PNG charts.")
    print("  Backup     : timed automatic backups in data/backup; restore replaces current data.")
    print("  Data       : export users (CSV/JSON) and books (JSON/CSV); import from JSON or CSV.")
    return False


def show_shortcut_help():
    print_section("Shortcut keys")
    print("  Numbers or the letters in brackets select menu items.")
    print("  0 or b : go back to the previous menu.")
    print("  ?      : show help for the current menu.")
    print("  !      : cancel the current input or operation.")
    return False


def help_menu():
    run_menu("Help", [
        ("1", "i", "Input format instructions", show_input_help),
        ("2", "f", "Function descriptions", show_function_help),
        ("3", "s", "Shortcut keys", show_shortcut_help),
    ], MAIN_HELP)


# ---------------- regular user functions ----------------

def user_borrow():
    bid = ask_validated("Book ID to borrow", validator.validate_book_id)
    if bid is None:
        return False
    _report(borrow_service.borrow_book(_me(), bid))
    return False


def user_return():
    bid = ask_validated("Book ID to return", validator.validate_book_id)
    if bid is None:
        return False
    _report(borrow_service.return_book(_me(), bid))
    return False


def user_reserve():
    bid = ask_validated("Book ID to reserve", validator.validate_book_id)
    if bid is None:
        return False
    _report(borrow_service.reserve_book(_me(), bid))
    return False


def book_search():
    print_section("Search books (press Enter to skip a condition; conditions are combined)")
    title = ask_validated("Title keyword (fuzzy)", validator.validate_book_name, optional=True)
    if title is None:
        return False
    author = ask_validated("Author (exact)", validator.validate_author, optional=True)
    if author is None:
        return False
    category = ask_validated("Category (exact)", validator.validate_category, optional=True)
    if category is None:
        return False
    book_id = ask_validated("Book ID (exact)", validator.validate_book_id, optional=True)
    if book_id is None:
        return False
    publisher = ask_validated("Publisher (exact)", validator.validate_publisher, optional=True)
    if publisher is None:
        return False
    rows = book_service.search_books(title=title or None, author=author or None,
                                     category=category or None, book_id=book_id or None,
                                     publisher=publisher or None)
    print_table(rows, BOOK_COLUMNS)
    return False


def book_status():
    bid = ask_validated("Book ID", validator.validate_book_id)
    if bid is None:
        return False
    status = book_service.get_book_status(bid)
    if status is None:
        print("  Book not found.")
        return False
    _show_book(status["book"])
    print_section("Current loans")
    print_table([{**r, "Status": "On loan"} for r in status["loans"]],
                [("StudentId", "Student ID"), ("BorrowTime", "Borrowed"), ("Status", "Status")])
    print_section("Reservation queue")
    print_table(status["queue"], [("QueueNumber", "Queue #"), ("StudentId", "Student ID")])
    print(f"  Total circulations recorded: {status['total_circulations']}")
    return False


def user_history():
    history = borrow_service.get_user_history(_me())
    if history is None:
        print("  History is unavailable right now.")
        return False
    print_section("Currently borrowed")
    rows = []
    for r in history["borrowed"]:
        rows.append({**r, "Status": "OVERDUE" if r["Overdue"] else "On loan"})
    print_table(rows, [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
                       ("DueDate", "Due"), ("Status", "Status")])
    print_section("Reservations")
    print_table(history["reserved"], [("BookId", "Book ID"), ("BookName", "Title"),
                                      ("BookingState", "Queue #")])
    print_section("Returned history")
    print_table(history["returned"], [("BookId", "Book ID"), ("BookName", "Title"),
                                      ("BorrowTime", "Borrowed"), ("ReturnTime", "Returned")])
    return False


def user_menu():
    if not auth_service.is_logged_in():
        print("  Please log in first.")
        return
    run_menu("Regular User Menu", [
        ("1", "o", "Borrow a book", user_borrow),
        ("2", "t", "Return a book", user_return),
        ("3", "v", "Reserve a book", user_reserve),
        ("4", "f", "Search books", book_search),
        ("5", "x", "Book status", book_status),
        ("6", "m", "My borrowing history", user_history),
    ], "User menu: borrow, return, reserve, search and view your history. "
       "Your own student ID is used automatically.", back_label="Back / Log out")


# ---------------- book management ----------------

def book_add():
    print_section("Add a book")
    title = ask_validated("Title", validator.validate_book_name)
    if title is None:
        return False
    book_id = ask_validated("Book ID (ISBN recommended; duplicates are not allowed)", validator.validate_book_id)
    if book_id is None:
        return False
    author = ask_validated("Author", validator.validate_author)
    if author is None:
        return False
    category = ask_validated("Category", validator.validate_category, optional=True)
    if category is None:
        return False
    publisher = ask_validated("Publisher", validator.validate_publisher, optional=True)
    if publisher is None:
        return False
    pub_date = ask_validated("Publication date (YYYY-MM-DD)", validator.validate_optional_date, optional=True)
    if pub_date is None:
        return False
    stock = ask_validated("Stock quantity", validator.validate_stock)
    if stock is None:
        return False
    _report(book_service.add_book(title, book_id, author, category or None, publisher or None,
                                  pub_date or None, int(stock)))
    return False


def book_update():
    bid = ask_validated("Book ID to update", validator.validate_book_id)
    if bid is None:
        return False
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  No book with that ID.")
        return False
    _show_book(book)
    fields = {
        "1": ("Title", "book_name", validator.validate_book_name, False),
        "2": ("Author", "auth", validator.validate_author, False),
        "3": ("Category", "category", validator.validate_category, True),
        "4": ("Publisher", "publisher", validator.validate_publisher, True),
        "5": ("Publication date", "publish_time", validator.validate_optional_date, True),
        "6": ("Stock quantity", "num_storage", validator.validate_stock, False),
    }
    print("  Fields: 1 Title, 2 Author, 3 Category, 4 Publisher, 5 Publication date, 6 Stock quantity")
    choice = ask("Field number to change")
    if choice is None:
        return False
    if choice not in fields:
        print("  Invalid field number.")
        return False
    label, key, validate, optional = fields[choice]
    value = ask_validated(f"New {label}", validate, optional=optional)
    if value is None:
        return False
    _report(book_service.update_book(bid, **{key: value}))
    return False


def book_delete():
    bid = ask_validated("Book ID to delete", validator.validate_book_id)
    if bid is None:
        return False
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  No book with that ID.")
        return False
    _show_book(book)
    if not confirm(f"Permanently delete book '{book['BookName']}' ({bid})?"):
        print("  Deletion cancelled.")
        return False
    _report(book_service.delete_book(bid))
    return False


def book_list_all():
    print_table(book_service.list_books(), BOOK_COLUMNS)
    return False


def book_menu():
    run_menu("Book Management", [
        ("1", "a", "Add a book", book_add),
        ("2", "u", "Update a book", book_update),
        ("3", "d", "Delete a book", book_delete),
        ("4", "f", "Search books", book_search),
        ("5", "l", "List all books", book_list_all),
        ("6", "x", "Book status", book_status),
    ], "Book management: add, update, delete (with confirmation) and search books.")


# ---------------- user management ----------------

def _role_name(row):
    return "Admin" if int(row.get("IsAdmin") or 0) == 1 else "User"


def user_list():
    rows = user_service.get_all_users()
    for row in rows:
        row["Role"] = _role_name(row)
    print_table(rows, USER_COLUMNS)
    return False


def user_view():
    sid = ask_validated("Student ID", validator.validate_student_id)
    if sid is None:
        return False
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
        return False
    print_section("User details")
    print(f"  Student ID : {user['StudentId']}")
    print(f"  Name       : {user['Name']}")
    print(f"  Role       : {_role_name(user)}")
    print(f"  Contact    : {user.get('tel') or '-'}")
    print(f"  Created    : {user.get('CreateTime')}")
    print(f"  Updated    : {user.get('UpdateTime')}")
    return False


def user_add():
    print_section("Add a user (administrator)")
    data = _collect_registration()
    if data is None:
        print("  Cancelled.")
        return False
    sid, name, pwd, tel = data
    ok, message = user_service.register_user(sid, name, pwd, tel or None)
    _report((ok, message))
    if ok and confirm("Grant administrator role to this user?"):
        _report(user_service.set_user_role(sid, True))
    return False


def user_update():
    sid = ask_validated("Student ID to update", validator.validate_student_id)
    if sid is None:
        return False
    if user_service.get_user_by_id(sid) is None:
        print("  User not found.")
        return False
    name = ask_validated("New name", validator.validate_name, optional=True)
    if name is None:
        return False
    tel = ask_validated("New contact", validator.validate_tel, optional=True)
    if tel is None:
        return False
    pwd = ask_password("New password (Enter to keep current)")
    if pwd:
        ok, err = validator.validate_password(pwd)
        if not ok:
            print(f"  Invalid input: {err}")
            return False
    _report(user_service.update_user(sid, name=name or None, tel=tel or None, password=pwd or None))
    return False


def user_delete():
    sid = ask_validated("Student ID to delete", validator.validate_student_id)
    if sid is None:
        return False
    if user_service.get_user_by_id(sid) is None:
        print("  User not found.")
        return False
    if not confirm(f"Permanently delete user {sid} and their history?"):
        print("  Deletion cancelled.")
        return False
    _report(user_service.delete_user(sid))
    return False


def user_set_role():
    sid = ask_validated("Student ID", validator.validate_student_id)
    if sid is None:
        return False
    role = ask("Role: 1) Administrator  2) Regular user")
    if role is None:
        return False
    if role not in ("1", "2"):
        print("  Invalid role choice.")
        return False
    _report(user_service.set_user_role(sid, role == "1"))
    return False


def user_menu_admin():
    run_menu("User Management", [
        ("1", "l", "List users", user_list),
        ("2", "v", "View user", user_view),
        ("3", "a", "Add user", user_add),
        ("4", "u", "Update user", user_update),
        ("5", "d", "Delete user", user_delete),
        ("6", "r", "Set user role", user_set_role),
    ], "User management: CRUD on accounts and role (permission) settings.")


# ---------------- circulation (administrator) ----------------

def circ_borrow():
    sid = ask_validated("Borrower student ID", validator.validate_student_id)
    if sid is None:
        return False
    bid = ask_validated("Book ID", validator.validate_book_id)
    if bid is None:
        return False
    _report(borrow_service.borrow_book(sid, bid))
    return False


def circ_return():
    sid = ask_validated("Borrower student ID", validator.validate_student_id)
    if sid is None:
        return False
    bid = ask_validated("Book ID", validator.validate_book_id)
    if bid is None:
        return False
    _report(borrow_service.return_book(sid, bid))
    return False


def circ_reserve():
    sid = ask_validated("Student ID", validator.validate_student_id)
    if sid is None:
        return False
    bid = ask_validated("Book ID", validator.validate_book_id)
    if bid is None:
        return False
    _report(borrow_service.reserve_book(sid, bid))
    return False


def circ_active_loans():
    print_table(borrow_service.list_active_loans(), LOAN_COLUMNS)
    return False


def circulation_menu():
    run_menu("Circulation Management", [
        ("1", "o", "Borrow for a user", circ_borrow),
        ("2", "t", "Return for a user", circ_return),
        ("3", "v", "Reserve for a user", circ_reserve),
        ("4", "l", "List active loans", circ_active_loans),
    ], "Circulation management: process loans and returns for any student ID.")


# ---------------- statistics ----------------

def stats_summary():
    summary = stats_service.get_summary()
    if not summary:
        print("  Statistics are unavailable right now.")
        return False
    print_section("System summary")
    labels = [("total_books", "Book titles"), ("total_copies", "Copies in stock"),
              ("total_users", "Registered users"), ("active_loans", "Current loans"),
              ("active_reservations", "Current reservations")]
    for key, label in labels:
        print(f"  {label:<20}: {summary.get(key, 0)}")
    return False


def stats_low_stock():
    print_section(f"Books with stock below {LOW_STOCK_THRESHOLD}")
    print_table(stats_service.get_low_stock_books(),
                [("BookId", "Book ID"), ("BookName", "Title"), ("NumStorage", "Stock")])
    return False


def stats_frequency():
    print_section("Circulation frequency (most borrowed first)")
    print_table(stats_service.get_circulation_frequency(),
                [("BookId", "Book ID"), ("BookName", "Title"), ("Times", "Times circulated")])
    return False


def stats_charts():
    paths = stats_service.generate_charts()
    if not paths:
        print("  No charts were generated (no data, or a plotting error occurred).")
        return False
    print_section("Charts saved")
    for path in paths:
        print(f"  {path}")
    return False


def statistics_menu():
    run_menu("System Statistics", [
        ("1", "s", "Summary", stats_summary),
        ("2", "l", "Low-stock books", stats_low_stock),
        ("3", "f", "Circulation frequency", stats_frequency),
        ("4", "c", "Generate charts (PNG)", stats_charts),
    ], "Statistics: totals, low-stock list, circulation ranking and PNG charts.")


# ---------------- data import / export ----------------

def data_export_users():
    fmt = _choose_format("csv")
    if fmt is None:
        return False
    _report(data_service.export_users(fmt))
    return False


def data_export_books():
    fmt = _choose_format("json")
    if fmt is None:
        return False
    _report(data_service.export_books(fmt))
    return False


def data_import_users():
    path = ask(f"Path to a .json or .csv user file (e.g. {FILE_PATHS['sample_data']})")
    if not path:
        print("  No file given.")
        return False
    _report(data_service.import_users(path))
    return False


def data_import_books():
    path = ask("Path to a .json or .csv book file")
    if not path:
        print("  No file given.")
        return False
    _report(data_service.import_books(path))
    return False


def data_menu():
    run_menu("Data Import / Export", [
        ("1", "e", "Export users (CSV default)", data_export_users),
        ("2", "x", "Export books (JSON default)", data_export_books),
        ("3", "i", "Import users", data_import_users),
        ("4", "j", "Import books", data_import_books),
    ], "Data: export users and books, or import them from JSON/CSV files.")


# ---------------- backup & recovery ----------------

def backup_now():
    _report(data_service.create_backup())
    return False


def backup_list():
    backups = data_service.list_backups()
    print_section("Backup files")
    if not backups:
        print("  (no backups found)")
    for path in backups:
        print(f"  {os.path.basename(path)}")
    return False


def backup_restore():
    backups = data_service.list_backups()
    if not backups:
        print("  No backup files found in data/backup.")
        return False
    print_section("Choose a backup to restore")
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {os.path.basename(path)}")
    choice = ask("Backup number (! to cancel)")
    if choice is None or not choice.isdigit() or not 1 <= int(choice) <= len(backups):
        print("  Restore cancelled.")
        return False
    target = backups[int(choice) - 1]
    if not confirm("Restore this backup? Current data will be replaced (a safety backup is made first)"):
        print("  Restore cancelled.")
        return False
    _report(data_service.restore_backup(target))
    return False


def backup_status():
    print_section("Automatic backup")
    print(f"  Interval         : every {BACKUP_INTERVAL_SECONDS // 3600} hour(s)")
    print(f"  Scheduler        : {'running' if auto_backup_scheduler.is_running() else 'not running'}")
    print(f"  Backup directory : {FILE_PATHS['backup_dir']}")
    return False


def backup_menu():
    run_menu("Backup & Recovery", [
        ("1", "n", "Back up now", backup_now),
        ("2", "l", "List backups", backup_list),
        ("3", "r", "Restore from backup", backup_restore),
        ("4", "a", "Automatic backup status", backup_status),
    ], "Backup: create backups, list them, restore (replaces data) or check the schedule.")


# ---------------- administrator menu ----------------

def admin_menu():
    if not auth_service.is_admin():
        print("  Access denied: administrator permission required.")
        return
    run_menu("Administrator Menu", [
        ("1", "u", "User management", user_menu_admin),
        ("2", "k", "Book management", book_menu),
        ("3", "c", "Circulation management", circulation_menu),
        ("4", "s", "System statistics", statistics_menu),
        ("5", "d", "Data import / export", data_menu),
        ("6", "p", "Backup & recovery", backup_menu),
        ("7", "r", "Regular user functions", user_menu),
    ], "Administrator menu: manage users, books, circulation, statistics, data and backups.")
