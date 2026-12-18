"""Multi-level command-line menus: main -> role menu -> functional submenus."""
import os

from cli.console import (
    CancelAction,
    ExitProgram,
    ask,
    ask_valid,
    confirm,
    pause,
    print_header,
    print_kv,
    print_table,
)
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS, LOW_STOCK_THRESHOLD, MAX_BORROW_ADMIN, MAX_BORROW_REGULAR
from services.auth_service import auth_service
from services.book_service import SEARCH_FIELDS, book_service
from services.borrow_service import borrow_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.backup_manager import backup_manager
from utils.chart_generator import chart_generator
from utils.data_io import export_books_json, export_users_csv, import_books, import_users
from utils.database import DatabaseError, db_manager
from utils.logger import log_error
from utils.validators import validator

BOOK_VIEW_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"),
    ("Category", "Category"), ("Publisher", "Publisher"), ("PublishTime", "Published"),
    ("NumStorage", "Stock"), ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved"),
]
USER_VIEW_COLUMNS = [
    ("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
    ("tel", "Contact"), ("CreateTime", "Created"),
]
LOAN_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
    ("DueDate", "Due"), ("Status", "Status"),
]
ACTIVE_LOAN_COLUMNS = [("StudentId", "Student ID")] + LOAN_COLUMNS
RESERVATION_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("BookingState", "Queue #"),
    ("BorrowTime", "Reserved on"),
]
RETURNED_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
    ("ReturnTime", "Returned"),
]


# ----- framework -----------------------------------------------------
def run_safely(handler):
    """Run a menu action, converting failures into friendly messages."""
    try:
        handler()
    except (ExitProgram, EOFError, KeyboardInterrupt):
        raise
    except CancelAction:
        print("\n  Action cancelled.")
    except DatabaseError as exc:
        print(f"\n  Error: {exc}")
    except Exception as exc:  # keep the program running on unexpected errors
        log_error("menu", f"{type(exc).__name__}: {exc}")
        print("\n  An unexpected error occurred, but the system is still running.")


def run_menu(title, options, back_label="Back"):
    """Show a menu. options: list of (shortcut, label, handler).

    Items can be chosen by number or shortcut letter. '0' or 'b' goes back,
    '?' shows help.
    """
    while True:
        print_header(title)
        for number, (shortcut, label, _) in enumerate(options, start=1):
            print(f"  {number}. {label}  [{shortcut}]")
        print(f"  0. {back_label}  [b]")
        print("  ?. Help  [?]")
        try:
            choice = ask("\nSelect an option: ").lower()
        except CancelAction:
            return
        if choice in ("0", "b"):
            return
        if choice == "?":
            show_help()
            continue
        handler = None
        for number, (shortcut, _, func) in enumerate(options, start=1):
            if choice in (str(number), shortcut):
                handler = func
                break
        if handler is None:
            print("  Invalid option. Please try again.")
            continue
        run_safely(handler)


def _ask_update(label, current, validator_fn, clearable=False, secret=False):
    """Prompt for an updated value. Enter keeps the current value (returns None)."""
    hint = "" if secret or current in (None, "") else f" [{current}]"
    while True:
        value = ask(f"{label}{hint}: ", secret=secret)
        if value == "":
            return None
        if clearable and value == "-":
            return ""
        ok, message = validator_fn(value)
        if ok:
            return value
        print(f"  Invalid input: {message}")


def _prompt_student_id(label="Student ID", use_current=True):
    current = auth_service.current_user if use_current else None
    prompt = f"{label} (Enter for {current['StudentId']}): " if current else f"{label}: "
    while True:
        value = ask(prompt)
        if not value and current:
            return current["StudentId"]
        ok, message = validator.validate_student_id(value)
        if ok:
            return value
        print(f"  Invalid input: {message}")


def _with_role(users):
    for user in users:
        user["Role"] = "Administrator" if int(user.get("IsAdmin") or 0) == 1 else "User"
    return users


# ----- help and system information -----------------------------------
def show_help():
    print_header("HELP")
    print("INPUT FORMATS")
    print("  Student ID : 1-20 letters or digits, no spaces or special characters")
    print("  Password   : 6-40 characters")
    print("  Name       : 1-20 characters (English or Chinese letters)")
    print("  Contact    : optional, up to 30 characters (phone or email)")
    print("  Book ID    : 1-30 characters (letters, digits, - _ . /)")
    print("  Title      : 1-30 characters; Author: 1-20; Category: 1-10; Publisher: 1-30")
    print("  Dates      : YYYY-MM-DD (must be a real calendar date)")
    print("  Stock      : non-negative whole number")
    print("  Import/export files: .json (list of records) or .csv (header row)")
    print("\nFUNCTIONS")
    print(f"  Borrow    : up to {MAX_BORROW_REGULAR} books for regular users, {MAX_BORROW_ADMIN} for administrators;")
    print("              at most 2 copies of the same book; loan period 30 days.")
    print("  Return    : returns a borrowed copy and restocks it.")
    print("  Reserve   : joins a queue when a book is out of stock.")
    print("  Search    : by title (partial), author, category, book ID or publisher; combine conditions.")
    print("  Admin     : user and book management, circulation oversight, statistics, charts, backups,")
    print("              data import/export.")
    print("\nSHORTCUT KEYS")
    print("  Use the option number or the letter in brackets. 0 or b = back, ? = help.")
    print("  /back cancels the current input at any prompt. Enter keeps a value during updates.")
    print("  Main menu: l=login, r=register, i=system info, h=help, x=exit.")
    pause()


def show_system_info():
    print_header("SYSTEM INFORMATION")
    print_kv([
        ("Database mode", db_mode_manager.mode),
        ("Database file", db_manager.db_path),
        ("Connection", "OK" if db_manager.test_connection() else "FAILED"),
        ("Log directory", FILE_PATHS["log_dir"]),
        ("Backup directory", FILE_PATHS["backup_dir"]),
        ("Chart directory", FILE_PATHS["charts_dir"]),
    ])
    try:
        overview = stats_service.get_overview()
        print_kv([("Registered users", overview["total_users"]), ("Books in catalogue", overview["total_books"])])
    except DatabaseError as exc:
        print(f"  Could not read statistics: {exc}")
    print("\nTable structure:")
    for table, columns in db_manager.describe_tables().items():
        names = ", ".join(col["name"] for col in columns)
        print(f"  {table}: {names}")
    pause()


def exit_system():
    if confirm("Exit the system?"):
        raise ExitProgram()


# ----- main menu and authentication ---------------------------------
def main_menu():
    run_menu("LIBRARY MANAGEMENT SYSTEM", [
        ("l", "Login", login_flow),
        ("r", "Register a new account", register_flow),
        ("i", "System information", show_system_info),
        ("h", "Help", show_help),
        ("x", "Exit system", exit_system),
    ], back_label="Exit system")


def login_flow():
    print_header("LOGIN")
    student_id = ask_valid("Student ID: ", validator.validate_student_id)
    password = ask("Password: ", secret=True)
    ok, message = auth_service.login(student_id, password)
    print(f"  {message}")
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
        print("  You have been logged out.")


def register_flow():
    print_header("USER REGISTRATION")
    sid = ask_valid("Student ID (1-20 letters/digits): ", validator.validate_student_id)
    name = ask_valid("Name: ", validator.validate_name)
    pwd = ask_valid("Password (6-40 characters): ", validator.validate_password, secret=True)
    tel = ask_valid("Contact (phone/email, optional, Enter to skip): ", validator.validate_tel)
    ok, message = user_service.register_user(sid, name, pwd, tel or None)
    print(f"  {message}")
    pause()


# ----- regular user menu ---------------------------------------------
def user_menu(back_label="Logout"):
    name = auth_service.current_user["Name"]
    run_menu(f"USER MENU - {name}", [
        ("w", "Borrow a book", borrow_flow),
        ("n", "Return a book", return_flow),
        ("v", "Reserve an out-of-stock book", reserve_flow),
        ("c", "Cancel a reservation", cancel_reservation_flow),
        ("m", "My borrowing records", my_records_flow),
        ("s", "Search books", book_search_flow),
        ("i", "Book status and details", book_status_flow),
    ], back_label=back_label)


def borrow_flow(use_current=True):
    print_header("BORROW BOOK")
    sid = _prompt_student_id("Borrower student ID", use_current)
    bid = ask_valid("Book ID: ", validator.validate_book_id)
    ok, message = borrow_service.borrow_book(sid, bid)
    print(f"  {message}")
    pause()


def return_flow(use_current=True):
    print_header("RETURN BOOK")
    sid = _prompt_student_id("Borrower student ID", use_current)
    bid = ask_valid("Book ID: ", validator.validate_book_id)
    ok, message = borrow_service.return_book(sid, bid)
    print(f"  {message}")
    pause()


def reserve_flow(use_current=True):
    print_header("RESERVE BOOK")
    sid = _prompt_student_id("Student ID", use_current)
    bid = ask_valid("Book ID: ", validator.validate_book_id)
    ok, message = borrow_service.reserve_book(sid, bid)
    print(f"  {message}")
    pause()


def cancel_reservation_flow(use_current=True):
    print_header("CANCEL RESERVATION")
    sid = _prompt_student_id("Student ID", use_current)
    bid = ask_valid("Book ID: ", validator.validate_book_id)
    ok, message = borrow_service.cancel_reservation(sid, bid)
    print(f"  {message}")
    pause()


def my_records_flow(use_current=True):
    sid = _prompt_student_id("Student ID", use_current)
    history = borrow_service.get_user_history(sid)
    print_header(f"CIRCULATION RECORDS - {sid}")
    print("Currently borrowed:")
    print_table(history["borrowed"], LOAN_COLUMNS)
    print("\nReservations:")
    print_table(history["reserved"], RESERVATION_COLUMNS)
    print("\nPast returns:")
    print_table(history["returned"], RETURNED_COLUMNS)
    pause()


def book_search_flow():
    print_header("BOOK SEARCH")
    print("  Fields: title (partial match), author, category, id, publisher (exact match)")
    print("  Enter a field and keyword; add more conditions if needed; press Enter on an empty field to search.")
    filters = {}
    while True:
        field = ask("Field: ").lower()
        if not field:
            break
        if field not in SEARCH_FIELDS:
            print("  Unknown field. Choose from: title, author, category, id, publisher.")
            continue
        keyword = ask(f"  {field} keyword: ")
        if not keyword:
            print("  Keyword cannot be empty.")
            continue
        filters[field] = keyword
    if not filters:
        print("  No search conditions were entered.")
        pause()
        return
    results = book_service.search_books_multi(filters)
    print_table(results, BOOK_VIEW_COLUMNS)
    pause()


def book_status_flow():
    print_header("BOOK STATUS")
    bid = ask_valid("Book ID: ", validator.validate_book_id)
    status = book_service.get_book_status(bid)
    if status is None:
        print("  Book not found.")
        pause()
        return
    book = status["book"]
    print_kv([
        ("Book ID", book["BookId"]), ("Title", book["BookName"]), ("Author", book["Auth"]),
        ("Category", book["Category"] or "-"), ("Publisher", book["Publisher"] or "-"),
        ("Published", book["PublishTime"] or "-"), ("Stock", book["NumStorage"]),
        ("Available", book["NumCanBorrow"]), ("Reservations", book["NumBookinged"]),
        ("Total circulation records", status["total_records"]),
    ])
    print("\nActive loans:")
    print_table(status["active_loans"], [("StudentId", "Student ID"), ("BorrowTime", "Borrowed")])
    print("\nReservation queue:")
    print_table(status["reservations"], [("StudentId", "Student ID"), ("BookingState", "Queue #")])
    pause()


# ----- administrator menu --------------------------------------------
def admin_menu():
    run_menu("ADMINISTRATOR MENU", [
        ("u", "User management", user_management_menu),
        ("k", "Book management", book_management_menu),
        ("c", "Circulation management", circulation_management_menu),
        ("s", "System statistics and charts", statistics_menu),
        ("d", "Data management (backup, import, export)", data_management_menu),
        ("r", "Regular user functions", lambda: user_menu(back_label="Back to administrator menu")),
    ], back_label="Logout")


def user_management_menu():
    run_menu("USER MANAGEMENT", [
        ("l", "List all users", list_users_flow),
        ("a", "Add user", add_user_flow),
        ("e", "Update user", update_user_flow),
        ("d", "Delete user", delete_user_flow),
        ("p", "Change user role (permissions)", change_role_flow),
    ], back_label="Back to administrator menu")


def list_users_flow():
    print_header("ALL USERS")
    print_table(_with_role(user_service.get_all_users()), USER_VIEW_COLUMNS)
    pause()


def add_user_flow():
    print_header("ADD USER")
    sid = ask_valid("Student ID: ", validator.validate_student_id)
    name = ask_valid("Name: ", validator.validate_name)
    pwd = ask_valid("Password (6-40 characters): ", validator.validate_password, secret=True)
    tel = ask_valid("Contact (optional, Enter to skip): ", validator.validate_tel)
    ok, message = user_service.register_user(sid, name, pwd, tel or None)
    print(f"  {message}")
    if ok and confirm("Grant administrator rights to this user?"):
        print(f"  {user_service.set_user_role(sid, True)[1]}")
    pause()


def _find_user(prompt="Student ID: "):
    sid = ask_valid(prompt, validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print(f"  User '{sid}' not found.")
    return user


def update_user_flow():
    print_header("UPDATE USER")
    user = _find_user()
    if user is None:
        pause()
        return
    print_kv([("Student ID", user["StudentId"]), ("Name", user["Name"]),
              ("Contact", user["tel"] or "-"),
              ("Role", "Administrator" if user["IsAdmin"] else "User")])
    print("  Press Enter to keep a value. Type '-' to clear the contact.")
    name = _ask_update("Name", user["Name"], validator.validate_name)
    tel = _ask_update("Contact", user["tel"], validator.validate_tel, clearable=True)
    password = _ask_update("New password (hidden)", None, validator.validate_password, secret=True)
    ok, message = user_service.update_user(user["StudentId"], name=name, tel=tel, password=password)
    print(f"  {message}")
    pause()


def delete_user_flow():
    print_header("DELETE USER")
    user = _find_user()
    if user is None:
        pause()
        return
    if not confirm(f"Permanently delete user '{user['StudentId']}' ({user['Name']})?"):
        print("  Deletion cancelled.")
        pause()
        return
    ok, message = user_service.delete_user(user["StudentId"])
    print(f"  {message}")
    pause()


def change_role_flow():
    print_header("CHANGE USER ROLE")
    user = _find_user()
    if user is None:
        pause()
        return
    current = "Administrator" if int(user["IsAdmin"] or 0) == 1 else "Regular user"
    print(f"  Current role of {user['StudentId']}: {current}")
    grant = confirm("Grant administrator rights? (answer N to set as regular user)")
    ok, message = user_service.set_user_role(user["StudentId"], grant)
    print(f"  {message}")
    pause()


def book_management_menu():
    run_menu("BOOK MANAGEMENT", [
        ("l", "List all books", list_books_flow),
        ("a", "Add book", add_book_flow),
        ("e", "Update book", update_book_flow),
        ("d", "Delete book", delete_book_flow),
        ("s", "Search books", book_search_flow),
        ("i", "Book status and circulation", book_status_flow),
    ], back_label="Back to administrator menu")


def list_books_flow():
    print_header("ALL BOOKS")
    print_table(book_service.get_all_books(), BOOK_VIEW_COLUMNS)
    pause()


def add_book_flow():
    print_header("ADD BOOK")
    title = ask_valid("Book title: ", validator.validate_book_title)
    bid = ask_valid("Book ID (ISBN or call number): ", validator.validate_book_id)
    author = ask_valid("Author: ", validator.validate_author)
    category = ask_valid("Category (optional): ", validator.validate_category)
    publisher = ask_valid("Publisher (optional): ", validator.validate_publisher)
    publish_time = ask_valid("Publication date (YYYY-MM-DD, optional): ", validator.validate_optional_date)
    stock = ask_valid("Stock quantity: ", validator.validate_stock)
    ok, message = book_service.add_book(title, bid, author, category or None, publisher or None,
                                        publish_time or None, int(stock))
    print(f"  {message}")
    pause()


def update_book_flow():
    print_header("UPDATE BOOK")
    bid = ask_valid("Book ID to update: ", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  Book not found.")
        pause()
        return
    print_kv([("Title", book["BookName"]), ("Author", book["Auth"]),
              ("Category", book["Category"] or "-"), ("Publisher", book["Publisher"] or "-"),
              ("Published", book["PublishTime"] or "-"), ("Stock", book["NumStorage"])])
    print("  Press Enter to keep a value. Type '-' to clear an optional field.")
    title = _ask_update("Title", book["BookName"], validator.validate_book_title)
    author = _ask_update("Author", book["Auth"], validator.validate_author)
    category = _ask_update("Category", book["Category"], validator.validate_category, clearable=True)
    publisher = _ask_update("Publisher", book["Publisher"], validator.validate_publisher, clearable=True)
    publish_time = _ask_update("Publication date", book["PublishTime"], validator.validate_optional_date,
                               clearable=True)
    stock = _ask_update("Stock quantity", book["NumStorage"], validator.validate_stock)
    ok, message = book_service.update_book(bid, title, author, category, publisher, publish_time, stock)
    print(f"  {message}")
    pause()


def delete_book_flow():
    print_header("DELETE BOOK")
    bid = ask_valid("Book ID to delete: ", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  Book not found.")
        pause()
        return
    if not confirm(f"Delete book '{book['BookName']}' (ID: {bid})? This cannot be undone."):
        print("  Deletion cancelled.")
        pause()
        return
    ok, message = book_service.delete_book(bid)
    print(f"  {message}")
    pause()


def circulation_management_menu():
    run_menu("CIRCULATION MANAGEMENT", [
        ("l", "View all active loans", list_active_loans_flow),
        ("w", "Borrow on behalf of a user", lambda: borrow_flow(use_current=False)),
        ("n", "Return on behalf of a user", lambda: return_flow(use_current=False)),
        ("v", "Reserve on behalf of a user", lambda: reserve_flow(use_current=False)),
    ], back_label="Back to administrator menu")


def list_active_loans_flow():
    print_header("ACTIVE LOANS")
    print_table(borrow_service.get_all_active_loans(), ACTIVE_LOAN_COLUMNS)
    pause()


def statistics_menu():
    run_menu("SYSTEM STATISTICS", [
        ("s", "Overview (totals, loans, reservations)", overview_flow),
        ("l", f"Books with stock below {LOW_STOCK_THRESHOLD}", low_stock_flow),
        ("f", "Circulation frequency ranking", frequency_flow),
        ("g", "Generate bar chart (circulation)", bar_chart_flow),
        ("p", "Generate pie chart (loan status)", pie_chart_flow),
        ("c", "Generate pie chart (stock by category)", category_chart_flow),
    ], back_label="Back to administrator menu")


def overview_flow():
    data = stats_service.get_overview()
    print_header("SYSTEM OVERVIEW")
    print_kv([
        ("Total books", data["total_books"]),
        ("Total users", data["total_users"]),
        ("Current loans", data["current_loans"]),
        ("Current reservations", data["current_reservations"]),
        ("Total copies in stock", data["total_copies"]),
        ("Copies available to borrow", data["available_copies"]),
    ])
    pause()


def low_stock_flow():
    rows = stats_service.get_low_stock_books(LOW_STOCK_THRESHOLD)
    print_header(f"BOOKS WITH STOCK BELOW {LOW_STOCK_THRESHOLD}")
    print_table(rows, [("BookName", "Title"), ("BookId", "Book ID"),
                       ("NumStorage", "Stock"), ("NumCanBorrow", "Available")])
    pause()


def frequency_flow():
    rows = stats_service.get_circulation_frequency()
    for rank, row in enumerate(rows, start=1):
        row["Rank"] = rank
    print_header("CIRCULATION FREQUENCY")
    print_table(rows, [("Rank", "Rank"), ("BookName", "Title"), ("BookId", "Book ID"),
                       ("times_borrowed", "Times circulated")])
    pause()


def _report_chart(path):
    if path:
        print(f"  Chart saved to: {path}")
    else:
        print("  The chart could not be generated (no data, or a file error; see logs/system.log).")
    pause()


def bar_chart_flow():
    _report_chart(chart_generator.circulation_bar_chart())


def pie_chart_flow():
    _report_chart(chart_generator.loan_status_pie_chart())


def category_chart_flow():
    _report_chart(chart_generator.category_pie_chart())


def data_management_menu():
    run_menu("DATA MANAGEMENT", [
        ("k", "Create database backup", backup_flow),
        ("r", "Restore database from backup", restore_flow),
        ("u", "Export users (CSV)", export_users_flow),
        ("o", "Export books (JSON)", export_books_flow),
        ("p", "Import users (JSON or CSV)", import_users_flow),
        ("m", "Import books (JSON or CSV)", import_books_flow),
    ], back_label="Back to administrator menu")


def backup_flow():
    path = backup_manager.create_backup()
    if path:
        print(f"  Backup created: {path}")
    else:
        print("  Backup failed. See logs/system.log for details.")
    pause()


def restore_flow():
    backups = backup_manager.list_backups()
    print_header("RESTORE DATABASE")
    if not backups:
        print(f"  No backup files found in {FILE_PATHS['backup_dir']}.")
        pause()
        return
    for number, path in enumerate(backups, start=1):
        print(f"  {number}. {os.path.basename(path)}")
    choice = ask("Select a backup number: ")
    if not choice.isdigit() or not 1 <= int(choice) <= len(backups):
        print("  Invalid selection.")
        pause()
        return
    selected = backups[int(choice) - 1]
    if not confirm("Restoring replaces the current data (a safety backup is made first). Continue?"):
        print("  Restore cancelled.")
        pause()
        return
    if backup_manager.restore_backup(selected):
        print("  Database restored successfully.")
    pause()


def export_users_flow():
    path = ask("Output file path (Enter for default): ")
    ok, message = export_users_csv(path or None)
    print(f"  {message}")
    pause()


def export_books_flow():
    path = ask("Output file path (Enter for default): ")
    ok, message = export_books_json(path or None)
    print(f"  {message}")
    pause()


def import_users_flow():
    path = ask("Path to .json or .csv file: ")
    if not path:
        print("  A file path is required.")
        pause()
        return
    ok, message = import_users(path)
    print(f"  {message}")
    pause()


def import_books_flow():
    path = ask("Path to .json or .csv file: ")
    if not path:
        print("  A file path is required.")
        pause()
        return
    ok, message = import_books(path)
    print(f"  {message}")
    pause()
