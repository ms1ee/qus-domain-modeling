"""Command-line interface: multi-level menus, input validation and confirmations."""
import getpass
from datetime import date, datetime, timedelta

from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS, LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_service import backup_scheduler, data_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.validators import validator

LINE = "=" * 66
SUB = "-" * 66

INPUT_FORMAT_HELP = """
  Student ID : 4-10 letters or digits (e.g. 2023001 or stu01). No spaces or symbols.
  Password   : 6-20 characters, no spaces. Stored only as an MD5 hash.
  Name       : 1-20 characters (Chinese or English).
  Contact    : optional; a phone number (digits, + and -) or an e-mail address (max 30).
  Book ID    : 1-30 letters, digits or hyphens (ISBN recommended). Must be unique.
  Title      : 1-30 characters.   Author: 1-20 characters.
  Category   : optional, max 10 characters.   Publisher: optional, max 30 characters.
  Date       : YYYY-MM-DD (e.g. 2024-05-31). The calendar date is validated.
  Quantity   : a non-negative whole number.
  Press Enter on an optional field to skip it (or to keep the current value when updating).
"""

FUNCTION_HELP = """
  Regular users : borrow books, return books, reserve books (join the queue),
                  cancel reservations, and query (search books, book status, own history).
  Administrators: user management (add/view/update/delete users, change roles),
                  book management (add/update/delete/search/status/import),
                  circulation management (borrow or return for a user, active and overdue loans),
                  system statistics with PNG charts saved to data/charts,
                  data import/export (users to CSV, books to JSON or CSV), backup and restore,
                  plus all regular user functions.
  Business rules: borrowing limit 3 books for users and 5 for administrators; loan period 30 days;
                  duplicate borrowing is blocked; out-of-stock books go to a reservation queue;
                  books with fewer than 3 copies appear in the low-stock report.
  First start   : a default administrator account is created: ID 'admin01'.
                  Change its password policy in production (see config/settings.py).
"""

SHORTCUT_HELP = """
  Every menu item can be chosen by its number or by its shortcut letter.
  0 or x : go back to the previous menu (or exit from the main menu).
  Main menu: l = login, r = register, i = system information, h = help, q = exit.
  Regular user menu: b = borrow, t = return, v = reserve, c = cancel reservation, f = query.
  Administrator menu: u = users, k = books, c = circulation, s = statistics, d = data, r = regular functions.
  Confirmations accept y (yes) or n (no).
"""


# ---------- input helpers ----------
def ask(prompt):
    return input(prompt).strip()


def ask_valid(prompt, check):
    while True:
        value = ask(prompt)
        ok, msg = check(value)
        if ok:
            return value
        print(f"  [!] {msg}")


def ask_optional(prompt, check):
    """Blank input returns None (skip / keep current value); otherwise the value must be valid."""
    while True:
        value = ask(prompt)
        if not value:
            return None
        ok, msg = check(value)
        if ok:
            return value
        print(f"  [!] {msg}")


def _read_secret(prompt):
    return getpass.getpass(prompt)


def ask_new_password():
    while True:
        value = _read_secret("Password (6-20 characters, no spaces): ")
        ok, msg = validator.validate_password(value)
        if not ok:
            print(f"  [!] {msg}")
            continue
        if _read_secret("Confirm password: ") != value:
            print("  [!] Passwords do not match. Please try again.")
            continue
        return value


def ask_optional_password():
    while True:
        value = _read_secret("New password (Enter to keep): ")
        if value == "":
            return None
        ok, msg = validator.validate_password(value)
        if ok:
            return value
        print(f"  [!] {msg}")


def ask_yes_no(prompt):
    while True:
        answer = ask(f"{prompt} (y/n): ").lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("  [!] Please answer y or n.")


def ask_confirm(action):
    print(f"  [?] {action}")
    return ask_yes_no("  Confirm")


def require_admin():
    if not auth_service.is_admin():
        print("  [!] Access denied: administrator privileges are required.")
        return False
    return True


def show_menu(title, items, back_label="Back"):
    """Display a menu and return the selected item number ('0' for back/exit)."""
    print(f"\n{LINE}\n {title}\n{LINE}")
    for number, shortcut, label in items:
        print(f"  [{number}] {label}   (shortcut: {shortcut})")
    print(f"  [0] {back_label}   (shortcut: 0 or x)")
    while True:
        choice = ask("Select an option: ").lower()
        if choice in ("0", "x"):
            return "0"
        for number, shortcut, _ in items:
            if choice in (number, shortcut):
                return number
        print("  [!] Unknown option. Enter the number or shortcut key shown.")


# ---------- output helpers ----------
def _cell(row, column):
    value = row.get(column)
    return "" if value is None else str(value)


def print_rows(rows, columns):
    if not rows:
        print("  (no records)")
        return
    widths = {c: max(len(c), max(len(_cell(r, c)) for r in rows)) for c in columns}
    header = " | ".join(c.ljust(widths[c]) for c in columns)
    print("  " + header)
    print("  " + "-" * len(header))
    for row in rows:
        print("  " + " | ".join(_cell(row, c).ljust(widths[c]) for c in columns))


def due_date_of(borrow_time):
    try:
        start = datetime.strptime(str(borrow_time), "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None
    return start + timedelta(days=LOAN_PERIOD_DAYS)


def annotate_loans(rows):
    for row in rows:
        due = due_date_of(row.get("BorrowTime"))
        row["DueDate"] = due.isoformat() if due else ""
        row["Status"] = ("OVERDUE" if due and date.today() > due else "on time") if due else ""
    return rows


def print_book_details(book):
    if not book:
        return
    print(SUB)
    fields = (("Title", "BookName"), ("Book ID", "BookId"), ("Author", "Auth"),
              ("Category", "Category"), ("Publisher", "Publisher"), ("Publish date", "PublishTime"),
              ("Stock", "NumStorage"), ("Available", "NumCanBorrow"), ("Reserved", "NumBookinged"))
    for label, key in fields:
        value = book.get(key)
        print(f"  {label:<13}: {'-' if value in (None, '') else value}")
    print(SUB)


def print_user_details(user):
    role = "Administrator" if user["IsAdmin"] else "Regular user"
    print(SUB)
    print(f"  Student ID   : {user['StudentId']}")
    print(f"  Name         : {user['Name']}")
    print(f"  Role         : {role}")
    print(f"  Contact      : {user.get('tel') or '-'}")
    print(f"  Created      : {user.get('CreateTime') or '-'}")
    print(SUB)


# ---------- system information ----------
def report_database_status():
    print(LINE)
    print(" Database initialisation")
    print(LINE)
    if not db_manager.test_connection():
        print("  Database status: CONNECTION FAILED. Check the database path and file permissions.")
        return False
    print(f"  Database status: CONNECTED ({db_mode_manager.mode}) at {db_manager.db_path}")
    for table in ("user", "book", "user_book"):
        try:
            columns = db_manager.get_table_info(table)
        except (DatabaseError, ValueError) as exc:
            print(f"  Table '{table}': ERROR ({exc})")
            continue
        description = ", ".join(f"{c['name']} {c['type']}" for c in columns)
        print(f"  Table '{table}' ({len(columns)} columns): {description}")
    return True


def show_system_info():
    print(LINE)
    print(" SYSTEM INFORMATION")
    print(LINE)
    report_database_status()
    print(f"  Log file      : {FILE_PATHS['log_file']}")
    print(f"  Charts folder : {FILE_PATHS['charts_dir']}")
    print(f"  Backup folder : {FILE_PATHS['backup_dir']}")
    print(f"  Auto backup   : {'running' if backup_scheduler.is_running() else 'stopped'}")


# ---------- help ----------
def help_menu():
    while True:
        choice = show_menu("HELP", [
            ("1", "i", "Input format instructions"),
            ("2", "f", "Function descriptions"),
            ("3", "k", "Shortcut keys"),
        ])
        if choice == "0":
            return
        if choice == "1":
            print(INPUT_FORMAT_HELP)
        elif choice == "2":
            print(FUNCTION_HELP)
        elif choice == "3":
            print(SHORTCUT_HELP)


# ---------- authentication ----------
def login_flow():
    print(f"\n{SUB}\n Login (enter 0 as the student ID to cancel)\n{SUB}")
    sid = ask("Student ID: ")
    if sid == "0":
        return
    password = _read_secret("Password: ")
    ok, msg = auth_service.login(sid, password)
    print(f"  {msg}")
    if not ok:
        return
    if auth_service.is_admin():
        admin_menu()
    else:
        user_menu()
    auth_service.logout()
    print("  You have been logged out.")


def register_flow():
    print(f"\n{SUB}\n New user registration\n{SUB}")
    sid = ask_valid("Student ID (4-10 letters/digits): ", validator.validate_student_id)
    name = ask_valid("Name (1-20 characters): ", validator.validate_name)
    password = ask_new_password()
    tel = ask_optional("Contact (phone/e-mail, optional, Enter to skip): ", validator.validate_contact)
    ok, msg = user_service.register_user(sid, name, password, tel)
    print(f"  {msg}")


# ---------- regular user functions ----------
def borrow_flow(sid):
    bid = ask_valid("Book ID to borrow: ", validator.validate_book_id)
    ok, msg = borrow_service.borrow_book(sid, bid)
    print(f"  {msg}")


def return_flow(sid):
    history = borrow_service.get_circulation_history(sid)
    if history["borrowed"]:
        print("  Your current loans:")
        print_rows(annotate_loans(history["borrowed"]), ["BookId", "BookName", "BorrowTime", "DueDate", "Status"])
    bid = ask_valid("Book ID to return: ", validator.validate_book_id)
    ok, msg = borrow_service.return_book(sid, bid)
    print(f"  {msg}")


def reserve_flow(sid):
    bid = ask_valid("Book ID to reserve: ", validator.validate_book_id)
    ok, msg = borrow_service.reserve_book(sid, bid)
    print(f"  {msg}")


def cancel_flow(sid):
    bid = ask_valid("Book ID of the reservation to cancel: ", validator.validate_book_id)
    ok, msg = borrow_service.cancel_reservation(sid, bid)
    print(f"  {msg}")


def search_books_flow():
    options = {
        "1": ("title", "Title (fuzzy match)"),
        "2": ("author", "Author (exact)"),
        "3": ("category", "Category (exact)"),
        "4": ("book_id", "Book ID (exact)"),
        "5": ("publisher", "Publisher (exact)"),
    }
    print(f"\n{SUB}")
    for key, (_, label) in options.items():
        print(f"  [{key}] {label}")
    choice = ask("Search by: ")
    if choice not in options:
        print("  [!] Unknown search type.")
        return
    by, label = options[choice]
    keyword = ask("Keyword: ")
    if not keyword:
        print("  [!] Keyword cannot be empty.")
        return
    results = book_service.search_books(by, keyword)
    print(f"  Found {len(results)} book(s):")
    print_rows(results, ["BookId", "BookName", "Auth", "Category", "Publisher",
                         "PublishTime", "NumStorage", "NumCanBorrow", "NumBookinged"])


def book_status_flow():
    bid = ask_valid("Book ID: ", validator.validate_book_id)
    status = book_service.get_book_status(bid)
    if status is None:
        print(f"  [!] Book '{bid}' was not found.")
        return
    print_book_details(status["book"])
    print("  Currently borrowed by:")
    print_rows(annotate_loans(status["borrowers"]), ["StudentId", "BorrowTime", "DueDate", "Status"])
    print("  Reservation queue:")
    print_rows(status["queue"], ["Position", "StudentId"])
    print(f"  Total times borrowed: {status['times_borrowed']}")


def my_history_flow(sid):
    history = borrow_service.get_circulation_history(sid)
    print(f"\n{SUB}\n Currently borrowed\n{SUB}")
    print_rows(annotate_loans(history["borrowed"]), ["BookId", "BookName", "BorrowTime", "DueDate", "Status"])
    print(f"\n{SUB}\n Reservations\n{SUB}")
    print_rows(history["reservations"], ["BookingState", "BookId", "BookName", "BorrowTime"])
    print(f"\n{SUB}\n Past records (returned)\n{SUB}")
    print_rows(history["history"], ["BookId", "BookName", "BorrowTime", "ReturnTime"])


def query_menu():
    sid = auth_service.current_user["StudentId"]
    while True:
        choice = show_menu("QUERY MENU", [
            ("1", "s", "Search books"),
            ("2", "d", "Book status and details"),
            ("3", "m", "My circulation history"),
        ])
        if choice == "0":
            return
        if choice == "1":
            search_books_flow()
        elif choice == "2":
            book_status_flow()
        elif choice == "3":
            my_history_flow(sid)


def user_menu():
    while True:
        sid = auth_service.current_user["StudentId"]
        choice = show_menu(f"REGULAR USER MENU (logged in as {sid})", [
            ("1", "b", "Borrow a book"),
            ("2", "t", "Return a book"),
            ("3", "v", "Reserve a book (join queue)"),
            ("4", "c", "Cancel a reservation"),
            ("5", "f", "Query"),
        ])
        if choice == "0":
            return
        if choice == "1":
            borrow_flow(sid)
        elif choice == "2":
            return_flow(sid)
        elif choice == "3":
            reserve_flow(sid)
        elif choice == "4":
            cancel_flow(sid)
        elif choice == "5":
            query_menu()


# ---------- administrator: user management ----------
def list_users():
    rows = user_service.get_all_users()
    for row in rows:
        row["Role"] = "Admin" if row["IsAdmin"] else "User"
    print_rows(rows, ["StudentId", "Name", "Role", "tel", "CreateTime"])


def add_user_admin():
    sid = ask_valid("Student ID (4-10 letters/digits): ", validator.validate_student_id)
    name = ask_valid("Name (1-20 characters): ", validator.validate_name)
    password = ask_new_password()
    tel = ask_optional("Contact (optional, Enter to skip): ", validator.validate_contact)
    is_admin = ask_yes_no("Grant administrator role?")
    ok, msg = user_service.create_user(sid, name, password, tel, is_admin)
    print(f"  {msg}")


def view_user_flow():
    sid = ask_valid("Student ID: ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print(f"  [!] User '{sid}' was not found.")
        return
    print_user_details(user)


def update_user_flow():
    sid = ask_valid("Student ID to update: ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print(f"  [!] User '{sid}' was not found.")
        return
    print_user_details(user)
    print("  Press Enter to keep the current value.")
    name = ask_optional("New name: ", validator.validate_name)
    password = ask_optional_password()
    tel = ask_optional("New contact: ", validator.validate_contact)
    if name is None and password is None and tel is None:
        print("  No changes were made.")
        return
    ok, msg = user_service.update_user(sid, name=name, password=password, tel=tel)
    print(f"  {msg}")


def delete_user_flow():
    sid = ask_valid("Student ID to delete: ", validator.validate_student_id)
    if sid == auth_service.current_user["StudentId"]:
        print("  [!] You cannot delete the account you are logged in with.")
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print(f"  [!] User '{sid}' was not found.")
        return
    if not ask_confirm(f"Delete user '{sid}' ({user['Name']})? Their records will be removed."):
        print("  Deletion cancelled.")
        return
    ok, msg = user_service.delete_user(sid)
    print(f"  {msg}")


def change_permission_flow():
    sid = ask_valid("Student ID: ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print(f"  [!] User '{sid}' was not found.")
        return
    current = "Administrator" if user["IsAdmin"] else "Regular user"
    print(f"  Current role: {current}")
    grant = ask_yes_no("Grant administrator privileges? (n = regular user)")
    if not grant and sid == auth_service.current_user["StudentId"]:
        print("  [!] You cannot remove your own administrator rights.")
        return
    ok, msg = user_service.set_admin_status(sid, grant)
    print(f"  {msg}")


def user_management_menu():
    if not require_admin():
        return
    while True:
        choice = show_menu("USER MANAGEMENT", [
            ("1", "a", "List all users"),
            ("2", "n", "Add a new user"),
            ("3", "v", "View user details"),
            ("4", "e", "Update user information"),
            ("5", "d", "Delete a user"),
            ("6", "p", "Change user permission (role)"),
        ])
        if choice == "0":
            return
        actions = {
            "1": list_users, "2": add_user_admin, "3": view_user_flow,
            "4": update_user_flow, "5": delete_user_flow, "6": change_permission_flow,
        }
        actions[choice]()


# ---------- administrator: book management ----------
def add_book_flow():
    title = ask_valid("Book title (1-30 characters): ", validator.validate_book_title)
    bid = ask_valid("Book ID (letters/digits/hyphens, ISBN recommended): ", validator.validate_book_id)
    author = ask_valid("Author (1-20 characters): ", validator.validate_author)
    category = ask_optional("Category (optional, max 10 characters): ", validator.validate_category)
    publisher = ask_optional("Publisher (optional, max 30 characters): ", validator.validate_publisher)
    publish_time = ask_optional("Publication date (optional, YYYY-MM-DD): ", validator.validate_date)
    stock = ask_valid("Stock quantity (non-negative integer): ", validator.validate_quantity)
    ok, msg = book_service.add_book(title, bid, author, category, publisher, publish_time, stock)
    print(f"  {msg}")


def update_book_flow():
    bid = ask_valid("Book ID to update: ", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print(f"  [!] Book '{bid}' was not found.")
        return
    print_book_details(book)
    print("  Press Enter to keep the current value.")
    changes = {}
    title = ask_optional("New title: ", validator.validate_book_title)
    author = ask_optional("New author: ", validator.validate_author)
    category = ask_optional("New category: ", validator.validate_category)
    publisher = ask_optional("New publisher: ", validator.validate_publisher)
    publish_time = ask_optional("New publication date (YYYY-MM-DD): ", validator.validate_date)
    stock = ask_optional("New stock quantity: ", validator.validate_quantity)
    for key, value in (("book_name", title), ("auth", author), ("category", category),
                       ("publisher", publisher), ("publish_time", publish_time), ("num_storage", stock)):
        if value is not None:
            changes[key] = value
    if not changes:
        print("  No changes were made.")
        return
    ok, msg = book_service.update_book(bid, **changes)
    print(f"  {msg}")
    if ok:
        print("  Updated record:")
        print_book_details(book_service.get_book_by_id(bid))


def delete_book_flow():
    bid = ask_valid("Book ID to delete: ", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print(f"  [!] Book '{bid}' was not found.")
        return
    if not ask_confirm(f"Delete book '{book['BookName']}' ({bid})? This cannot be undone."):
        print("  Deletion cancelled.")
        return
    ok, msg = book_service.delete_book(bid)
    print(f"  {msg}")


def list_books_flow():
    rows = book_service.get_all_books()
    print(f"  Total: {len(rows)} book(s)")
    print_rows(rows, ["BookId", "BookName", "Auth", "Category", "NumStorage", "NumCanBorrow", "NumBookinged"])


def book_management_menu():
    if not require_admin():
        return
    while True:
        choice = show_menu("BOOK MANAGEMENT", [
            ("1", "a", "Add a book"),
            ("2", "u", "Update a book"),
            ("3", "d", "Delete a book"),
            ("4", "s", "Search books"),
            ("5", "v", "View book status"),
            ("6", "l", "List all books"),
            ("7", "i", "Import books (JSON/CSV)"),
        ])
        if choice == "0":
            return
        actions = {
            "1": add_book_flow, "2": update_book_flow, "3": delete_book_flow,
            "4": search_books_flow, "5": book_status_flow, "6": list_books_flow,
            "7": import_books_flow,
        }
        actions[choice]()


def import_books_flow():
    path = ask("Path to a .json or .csv file: ")
    ok, msg = data_service.import_books(path)
    print(f"  {msg}")


# ---------- administrator: circulation management ----------
def admin_borrow_flow():
    sid = ask_valid("Student ID: ", validator.validate_student_id)
    bid = ask_valid("Book ID: ", validator.validate_book_id)
    ok, msg = borrow_service.borrow_book(sid, bid)
    print(f"  {msg}")


def admin_return_flow():
    sid = ask_valid("Student ID: ", validator.validate_student_id)
    bid = ask_valid("Book ID: ", validator.validate_book_id)
    ok, msg = borrow_service.return_book(sid, bid)
    print(f"  {msg}")


def active_loans_flow(overdue_only=False):
    loans = annotate_loans(borrow_service.get_active_loans())
    if overdue_only:
        loans = [loan for loan in loans if loan["Status"] == "OVERDUE"]
    print(f"  {len(loans)} record(s):")
    print_rows(loans, ["StudentId", "BookId", "BookName", "BorrowTime", "DueDate", "Status"])


def circulation_management_menu():
    if not require_admin():
        return
    while True:
        choice = show_menu("CIRCULATION MANAGEMENT", [
            ("1", "b", "Borrow a book for a user"),
            ("2", "t", "Return a book for a user"),
            ("3", "a", "List all active loans"),
            ("4", "o", "List overdue loans"),
        ])
        if choice == "0":
            return
        if choice == "1":
            admin_borrow_flow()
        elif choice == "2":
            admin_return_flow()
        elif choice == "3":
            active_loans_flow()
        elif choice == "4":
            active_loans_flow(overdue_only=True)


# ---------- administrator: statistics ----------
def statistics_menu():
    if not require_admin():
        return
    overview = stats_service.get_overview()
    if overview is None:
        print("  [!] Statistics are unavailable because of a database error.")
        return
    print(f"\n{LINE}\n SYSTEM STATISTICS\n{LINE}")
    print(f"  Book titles        : {overview['titles']}")
    print(f"  Book copies        : {overview['copies']}")
    print(f"  Registered users   : {overview['users']}")
    print(f"  Current loans      : {overview['active_loans']}")
    print(f"  Reservations       : {overview['reservations']}")
    print(f"\n  Books with insufficient stock (fewer than {LOW_STOCK_THRESHOLD} copies):")
    print_rows(stats_service.get_low_stock_books(LOW_STOCK_THRESHOLD), ["BookId", "BookName", "NumStorage"])
    print("\n  Circulation frequency (most borrowed first):")
    print_rows(stats_service.get_circulation_frequency(), ["BookId", "BookName", "Times"])
    if ask_yes_no("\nGenerate PNG statistical charts into data/charts?"):
        paths = stats_service.generate_charts()
        if paths:
            for path in paths:
                print(f"  Chart saved: {path}")
        else:
            print("  [!] No chart could be generated (no data or a file error).")


# ---------- administrator: data management ----------
def export_users_flow():
    ok, msg = data_service.export_users_csv()
    print(f"  {msg}")


def export_books_json_flow():
    ok, msg = data_service.export_books_json()
    print(f"  {msg}")


def export_books_csv_flow():
    ok, msg = data_service.export_books_csv()
    print(f"  {msg}")


def import_users_flow():
    path = ask("Path to a .json or .csv user file: ")
    ok, msg = data_service.import_users(path)
    print(f"  {msg}")


def backup_now_flow():
    ok, msg = data_service.backup_database()
    print(f"  {msg}")


def restore_flow():
    backups = data_service.list_backups()
    if not backups:
        print(f"  No backup files found in {FILE_PATHS['backup_dir']}.")
        return
    for index, path in enumerate(backups, start=1):
        print(f"  [{index}] {path}")
    choice = ask("Backup number to restore (Enter to cancel): ")
    if not choice:
        return
    if not choice.isdigit() or not 1 <= int(choice) <= len(backups):
        print("  [!] Invalid backup number.")
        return
    if not ask_confirm("Restoring overwrites the current database (a safety backup is made first)."):
        print("  Restore cancelled.")
        return
    ok, msg = data_service.restore_database(backups[int(choice) - 1])
    print(f"  {msg}")


def auto_backup_flow():
    if backup_scheduler.is_running():
        print("  Automatic backup is already running.")
        return
    started = backup_scheduler.start()
    print("  Automatic backup started (every 24 hours)." if started else "  Could not start automatic backup.")


def data_management_menu():
    if not require_admin():
        return
    while True:
        choice = show_menu("DATA IMPORT / EXPORT AND BACKUP", [
            ("1", "u", "Export users to CSV"),
            ("2", "j", "Export books to JSON"),
            ("3", "v", "Export books to CSV"),
            ("4", "i", "Import users (JSON/CSV)"),
            ("5", "k", "Import books (JSON/CSV)"),
            ("6", "p", "Create a backup now"),
            ("7", "r", "Restore from a backup"),
            ("8", "a", "Start automatic daily backup"),
        ])
        if choice == "0":
            return
        actions = {
            "1": export_users_flow, "2": export_books_json_flow, "3": export_books_csv_flow,
            "4": import_users_flow, "5": import_books_flow, "6": backup_now_flow,
            "7": restore_flow, "8": auto_backup_flow,
        }
        actions[choice]()


# ---------- administrator main menu ----------
def admin_menu():
    if not require_admin():
        return
    while True:
        admin_id = auth_service.current_user["StudentId"]
        choice = show_menu(f"ADMINISTRATOR MENU (logged in as {admin_id})", [
            ("1", "u", "User management"),
            ("2", "k", "Book management"),
            ("3", "c", "Circulation management"),
            ("4", "s", "System statistics and charts"),
            ("5", "d", "Data import/export and backup"),
            ("6", "r", "Regular user functions"),
        ])
        if choice == "0":
            return
        if choice == "1":
            user_management_menu()
        elif choice == "2":
            book_management_menu()
        elif choice == "3":
            circulation_management_menu()
        elif choice == "4":
            statistics_menu()
        elif choice == "5":
            data_management_menu()
        elif choice == "6":
            user_menu()


# ---------- main application ----------
def run_app():
    print(LINE)
    print("  LIBRARY MANAGEMENT SYSTEM")
    print(LINE)
    report_database_status()
    backup_scheduler.start()
    while True:
        choice = show_menu("MAIN MENU", [
            ("1", "l", "User login"),
            ("2", "r", "User registration"),
            ("3", "i", "System information"),
            ("4", "h", "Help"),
            ("5", "q", "Exit system"),
        ], back_label="Exit system")
        if choice == "1":
            login_flow()
        elif choice == "2":
            register_flow()
        elif choice == "3":
            show_system_info()
        elif choice == "4":
            help_menu()
        elif choice in ("5", "0"):
            if ask_yes_no("Exit the system?"):
                break
    backup_scheduler.stop()
    print("Thank you for using the Library Management System. Goodbye!")
