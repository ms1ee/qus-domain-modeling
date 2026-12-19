"""Multi-level command-line menus with role-based access control."""
import functools

from config.database_mode import db_mode_manager
from config.settings import (FILE_PATHS, LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD,
                             MAX_BORROW_ADMIN, MAX_BORROW_USER)
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.statistics_service import statistics_service
from services.user_service import user_service
from ui.console import (Cancelled, ask, ask_password, confirm, print_header,
                        print_table, read_password)
from utils.database import PRD_TABLES, db_manager
from utils.logger import log_error
from utils.validators import validator

BOOK_HEADERS = ["Book ID", "Title", "Author", "Category", "Publisher",
                "Published", "Stock", "Available", "Reserved"]


# ----- helpers ----------------------------------------------------------
def _is_admin():
    user = auth_service.current_user
    return user is not None and user.is_administrator


def admin_only(func):
    """Permission check executed before every administrator operation."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not _is_admin():
            print("Access denied: administrator privileges are required.")
            return False
        return func(*args, **kwargs)
    return wrapper


def _book_rows(books):
    return [[b.book_id, b.book_name, b.auth, b.category or "-", b.publisher or "-",
             b.publish_time or "-", b.num_storage, b.num_can_borrow, b.num_booked]
            for b in books]


def _print_loans(loans):
    print_table(["Student ID", "Name", "Book ID", "Title", "Borrowed", "Due", "Overdue"],
                [[l["StudentId"], l["Name"], l["BookId"], l["BookName"], l["BorrowTime"],
                  l["due_date"] or "-", "YES" if l["overdue"] else "no"] for l in loans])


def run_menu(title, options, back_label="Back", back_keys=("0",)):
    """Run a menu loop. options: list of (shortcut_keys, label, handler).
    A handler returning a truthy value leaves the menu. Returns when leaving."""
    while True:
        print_header(title)
        for keys, label, _ in options:
            print(f"  [{'/'.join(keys)}] {label}")
        print(f"  [0] {back_label}    [?] Help")
        choice = input("Select an option: ").strip().lower()
        if choice in back_keys:
            return
        if choice == "?":
            show_help()
            continue
        handler = next((h for keys, _, h in options if choice in keys), None)
        if handler is None:
            print("Invalid option. Please try again, or press '?' for help.")
            continue
        try:
            leave = handler()
        except Cancelled:
            print("Operation cancelled.")
            leave = False
        except Exception as exc:  # keep the program running on unexpected errors
            log_error(f"menu:{title}", repr(exc))
            print("An unexpected error occurred. The operation was not completed.")
            leave = False
        if leave:
            return


# ----- help ---------------------------------------------------------------
def _help_input_formats():
    print("""
Input formats:
  Student ID : 4-12 characters, letters and digits only (e.g. 2024001, admin)
  Name       : 1-20 characters; letters, digits, spaces, '.', '-', apostrophes
  Password   : 6-32 characters, no leading/trailing spaces
  Contact    : optional, up to 30 characters (phone number or e-mail)
  Book ID    : 1-30 characters, letters/digits/hyphens (ISBN recommended)
  Title      : 1-30 characters;  Author: 1-20;  Category: 1-10;  Publisher: 1-30
  Date       : YYYY-MM-DD (a real calendar date), e.g. 2024-03-15
  Quantity   : whole number >= 0
  File paths : .json or .csv files for import/export
Type /back at any prompt to cancel the current operation.
""")


def _help_functions():
    print(f"""
Functions:
  Regular users : borrow (max {MAX_BORROW_USER} books at a time), return, reserve
                  out-of-stock books (queue), view your circulation records,
                  search books, and view book status.
  Administrators: user management, book management (add/update/delete/search),
                  circulation management, statistics and charts, data import/export,
                  backup and recovery. Administrators may borrow up to {MAX_BORROW_ADMIN} books.
  Loan period   : {LOAN_PERIOD_DAYS} days. Books with fewer than {LOW_STOCK_THRESHOLD} available
                  copies are listed as low stock.
""")


def _help_shortcuts():
    print("""
Shortcut keys:
  Main menu  : l = login, n = register, i = system information, h = help, q = exit
  User menu  : b = borrow, r = return, v = reserve, m = my records, s = search,
               d = book status, x = logout
  Admin menu : u = users, k = books, c = circulation, t = statistics,
               e = data import/export, p = backup, f = regular user functions, x = logout
  Everywhere : 0 = back, ? = help, /back = cancel the current prompt
""")


def show_help():
    run_menu("Help", [
        (("1",), "Input format instructions", _help_input_formats),
        (("2",), "Function descriptions", _help_functions),
        (("3", "k"), "Shortcut keys", _help_shortcuts),
    ])


# ----- system information ------------------------------------------------
def show_table_structures():
    for table in PRD_TABLES:
        columns = db_manager.get_table_structure(table)
        print(f"\nTable '{table}':")
        if not columns:
            print("  (table not accessible)")
            continue
        print_table(["#", "Column", "Type", "Null", "Key"],
                    [[c["cid"], c["name"], c["type"], "NOT NULL" if c["notnull"] else "",
                      "PK" if c["pk"] else ""] for c in columns])


def system_information():
    print_header("System Information")
    print(f"Database mode  : {db_mode_manager.mode}")
    print(f"Database file  : {db_manager.db_path}")
    print(f"Connection     : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"Log file       : {FILE_PATHS['log_file']}")
    print(f"Chart directory: {FILE_PATHS['chart_dir']}")
    print(f"Backup directory: {FILE_PATHS['backup_dir']}")
    print(f"Loan period    : {LOAN_PERIOD_DAYS} days")
    print(f"Borrow limits  : regular users {MAX_BORROW_USER}, administrators {MAX_BORROW_ADMIN}")
    show_table_structures()
    return False


# ----- authentication -----------------------------------------------------
def login_flow():
    student_id = ask("Student ID", validator.validate_student_id)
    password = read_password("Password")
    ok, message = auth_service.login(student_id, password)
    print(message)
    if not ok:
        return False
    try:
        if auth_service.current_user.is_administrator:
            admin_menu()
        else:
            user_menu()
    finally:
        auth_service.logout()
    print("You have logged out.")
    return False


def register_flow():
    student_id = ask("Student ID (4-12 letters/digits)", validator.validate_student_id)
    name = ask("Name", validator.validate_name)
    password = ask_password("Password (6-32 characters)", validator.validate_password)
    confirm_password = read_password("Confirm password")
    if confirm_password != password:
        print("Error: the passwords do not match. Registration cancelled.")
        return False
    tel = ask("Contact (phone or e-mail, optional)", validator.validate_tel, allow_empty=True)
    _, message = user_service.register_user(student_id, name, password, tel)
    print(message)
    return False


# ----- regular user menu -------------------------------------------------
def borrow_action():
    student_id = auth_service.current_user.student_id
    book_id = ask("Book ID", validator.validate_book_id)
    print(borrow_service.borrow_book(student_id, book_id)[1])
    return False


def return_action():
    student_id = auth_service.current_user.student_id
    book_id = ask("Book ID", validator.validate_book_id)
    print(borrow_service.return_book(student_id, book_id)[1])
    return False


def reserve_action():
    student_id = auth_service.current_user.student_id
    book_id = ask("Book ID", validator.validate_book_id)
    print(borrow_service.reserve_book(student_id, book_id)[1])
    return False


def my_records_action():
    data = borrow_service.get_user_circulation(auth_service.current_user.student_id)
    print("\n-- Currently borrowed --")
    print_table(["Book ID", "Title", "Borrowed", "Due", "Overdue"],
                [[r["BookId"], r["BookName"], r["BorrowTime"], r["due_date"] or "-",
                  "YES" if r["overdue"] else "no"] for r in data["borrowed"]])
    print("\n-- Reservations --")
    print_table(["Book ID", "Title", "Queue number"],
                [[r["BookId"], r["BookName"], r["BookingState"]] for r in data["reservations"]])
    print("\n-- Returned history --")
    print_table(["Book ID", "Title", "Borrowed", "Returned"],
                [[r["BookId"], r["BookName"], r["BorrowTime"], r["ReturnTime"]]
                 for r in data["history"]])
    return False


def search_books_action():
    print("Search by: [1] title (fuzzy)  [2] author  [3] category  "
          "[4] publisher  [5] book ID  [6] combined conditions")
    choice = input("Choose a search type: ").strip()
    if choice == "6":
        title = ask("Title keyword (optional)", allow_empty=True)
        author = ask("Author (optional)", allow_empty=True)
        category = ask("Category (optional)", allow_empty=True)
        publisher = ask("Publisher (optional)", allow_empty=True)
        book_id = ask("Book ID (optional)", allow_empty=True)
        books = book_service.search_books(title=title, author=author, category=category,
                                          publisher=publisher, book_id=book_id)
    else:
        criteria = {"1": "title", "2": "author", "3": "category", "4": "publisher", "5": "book_id"}
        if choice not in criteria:
            print("Invalid search type.")
            return False
        keyword = ask("Keyword")
        books = book_service.search_books(**{criteria[choice]: keyword})
    if not books:
        print("No matching books found.")
    else:
        print_table(BOOK_HEADERS, _book_rows(books))
    return False


def book_status_action():
    book_id = ask("Book ID", validator.validate_book_id)
    status = book_service.get_book_status(book_id)
    if status is None:
        print("Book not found.")
        return False
    book = status["book"]
    print(f"\nTitle: {book.book_name}\nAuthor: {book.auth}\nCategory: {book.category or '-'}")
    print(f"Publisher: {book.publisher or '-'}\nPublished: {book.publish_time or '-'}")
    print(f"Stock: {book.num_storage}  Available: {book.num_can_borrow}  "
          f"On loan: {book.on_loan}  Reserved: {book.num_booked}")
    print(f"Total circulation records: {status['circulation_count']}")
    print("\n-- Current borrowers --")
    print_table(["Student ID", "Name", "Borrowed"],
                [[b["StudentId"], b["Name"], b["BorrowTime"]] for b in status["borrowers"]])
    print("\n-- Reservation queue --")
    print_table(["Queue", "Student ID", "Name"],
                [[q["BookingState"], q["StudentId"], q["Name"]] for q in status["reservations"]])
    return False


def user_menu():
    user = auth_service.current_user
    run_menu(f"User Menu - {user.name}", [
        (("1", "b"), "Borrow a book", borrow_action),
        (("2", "r"), "Return a book", return_action),
        (("3", "v"), "Reserve an out-of-stock book", reserve_action),
        (("4", "m"), "My circulation records", my_records_action),
        (("5", "s"), "Search books", search_books_action),
        (("6", "d"), "Book status details", book_status_action),
    ], back_label="Logout", back_keys=("0", "x"))


# ----- administrator: user management -----------------------------------
def _list_users():
    users = user_service.get_all_users()
    print_table(["Student ID", "Name", "Role", "Contact", "Created"],
                [[u.student_id, u.name, u.role_name, u.tel or "-", u.create_time or "-"]
                 for u in users])
    return False


def _update_user_action():
    student_id = ask("Student ID of the user to update", validator.validate_student_id)
    if user_service.get_user_by_id(student_id) is None:
        print("User not found.")
        return False
    name = ask("New name (Enter to keep)", validator.validate_name, allow_empty=True)
    password = ask_password_optional()
    tel = ask("New contact (Enter to keep, '-' to clear)", validator.validate_tel, allow_empty=True)
    if tel == "-":
        tel = ""
    _, message = user_service.update_user(student_id, name=name, password=password, tel=tel)
    print(message)
    return False


def ask_password_optional():
    raw = read_password("New password (Enter to keep)")
    if raw == "":
        return None
    ok, error = validator.validate_password(raw)
    if not ok:
        print(f"Error: {error}. Password not changed.")
        return None
    return raw


def _delete_user_action():
    student_id = ask("Student ID of the user to delete", validator.validate_student_id)
    if not confirm(f"Are you sure you want to delete user {student_id}? This cannot be undone"):
        print("Deletion cancelled.")
        return False
    _, message = user_service.delete_user(student_id)
    print(message)
    return False


def _change_privilege_action():
    student_id = ask("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("User not found.")
        return False
    print(f"Current role of {student_id}: {user.role_name}")
    make_admin = confirm("Grant administrator privileges (answer 'n' to make a regular user)?")
    _, message = user_service.set_privilege(student_id, make_admin)
    print(message)
    return False


@admin_only
def user_management_menu():
    run_menu("User Management", [
        (("1", "l"), "List all users", _list_users),
        (("2", "a"), "Add a user (registration)", register_flow),
        (("3", "u"), "Update user information", _update_user_action),
        (("4", "d"), "Delete a user", _delete_user_action),
        (("5", "p"), "Change privilege level", _change_privilege_action),
    ])


# ----- administrator: book management -----------------------------------
def _add_book_action():
    book_id = ask("Book ID (ISBN recommended)", validator.validate_book_id)
    if book_service.get_book_by_id(book_id) is not None:
        print(f"Book ID {book_id} already exists. Use 'Update book' to modify it.")
        return False
    title = ask("Book title", validator.validate_book_title)
    author = ask("Author", validator.validate_author)
    category = ask("Category (optional)", validator.validate_category, allow_empty=True)
    publisher = ask("Publisher (optional)", validator.validate_publisher, allow_empty=True)
    publish_time = ask("Publication date YYYY-MM-DD (optional)", validator.validate_date,
                       allow_empty=True)
    stock = ask("Stock quantity", lambda v: validator.validate_non_negative_int(v, "Stock quantity"))
    _, message = book_service.add_book(title, book_id, author, category, publisher,
                                       publish_time, int(stock))
    print(message)
    return False


def _update_book_action():
    book_id = ask("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("Book not found.")
        return False
    print(f"Current: '{book.book_name}' by {book.auth}, stock {book.num_storage}, "
          f"available {book.num_can_borrow}. Press Enter to keep a field.")
    changes = {
        "book_name": ask("Title", validator.validate_book_title, allow_empty=True),
        "auth": ask("Author", validator.validate_author, allow_empty=True),
        "category": ask("Category", validator.validate_category, allow_empty=True),
        "publisher": ask("Publisher", validator.validate_publisher, allow_empty=True),
        "publish_time": ask("Publication date YYYY-MM-DD", validator.validate_date, allow_empty=True),
    }
    stock = ask("Stock quantity", lambda v: validator.validate_non_negative_int(v, "Stock quantity"),
                allow_empty=True)
    changes["num_storage"] = int(stock) if stock is not None else None
    _, message = book_service.update_book(book_id, **changes)
    print(message)
    return False


def _delete_book_action():
    book_id = ask("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("Book not found.")
        return False
    if not confirm(f"Delete '{book.book_name}' ({book_id})? Its circulation history will be removed"):
        print("Deletion cancelled.")
        return False
    _, message = book_service.delete_book(book_id)
    print(message)
    return False


def _list_books_action():
    print_table(BOOK_HEADERS, _book_rows(book_service.search_books()))
    return False


@admin_only
def book_management_menu():
    run_menu("Book Management", [
        (("1", "a"), "Add a book", _add_book_action),
        (("2", "u"), "Update book information", _update_book_action),
        (("3", "d"), "Delete a book", _delete_book_action),
        (("4", "s"), "Search books", search_books_action),
        (("5", "l"), "List all books", _list_books_action),
        (("6", "i"), "Book status details", book_status_action),
    ])


# ----- administrator: circulation ---------------------------------------
def _active_loans_action():
    _print_loans(borrow_service.get_active_loans())
    return False


def _overdue_loans_action():
    _print_loans(borrow_service.get_overdue_loans())
    return False


def _borrow_for_user_action():
    student_id = ask("Student ID", validator.validate_student_id)
    book_id = ask("Book ID", validator.validate_book_id)
    print(borrow_service.borrow_book(student_id, book_id)[1])
    return False


def _return_for_user_action():
    student_id = ask("Student ID", validator.validate_student_id)
    book_id = ask("Book ID", validator.validate_book_id)
    print(borrow_service.return_book(student_id, book_id)[1])
    return False


def _reserve_for_user_action():
    student_id = ask("Student ID", validator.validate_student_id)
    book_id = ask("Book ID", validator.validate_book_id)
    print(borrow_service.reserve_book(student_id, book_id)[1])
    return False


@admin_only
def circulation_menu():
    run_menu("Circulation Management", [
        (("1", "l"), "List active loans", _active_loans_action),
        (("2", "o"), "List overdue loans", _overdue_loans_action),
        (("3", "b"), "Borrow a book for a user", _borrow_for_user_action),
        (("4", "r"), "Return a book for a user", _return_for_user_action),
        (("5", "v"), "Reserve a book for a user", _reserve_for_user_action),
    ])


# ----- administrator: statistics ----------------------------------------
def _summary_action():
    s = statistics_service.get_summary()
    print_table(["Metric", "Value"], [
        ["Total books", s["total_books"]],
        ["Total users", s["total_users"]],
        ["Current loans", s["current_loans"]],
        ["Current reservations", s["current_reservations"]],
        ["Total copies", s["total_copies"]],
        ["Available copies", s["available_copies"]],
    ])
    return False


def _low_stock_action():
    rows = statistics_service.get_low_stock_books(LOW_STOCK_THRESHOLD)
    print(f"\nBooks with fewer than {LOW_STOCK_THRESHOLD} available copies:")
    print_table(["Book ID", "Title", "Current stock", "Total stock"],
                [[r["BookId"], r["BookName"], r["current_stock"], r["total_stock"]] for r in rows])
    return False


def _frequency_action():
    rows = statistics_service.get_circulation_frequency()
    print_table(["Book ID", "Title", "Circulation count"],
                [[r["BookId"], r["BookName"], r["times"]] for r in rows])
    return False


def _charts_action():
    paths = statistics_service.generate_charts()
    if not paths:
        print("No charts were generated (no data or a file error occurred).")
    for path in paths:
        print(f"Chart saved: {path}")
    return False


@admin_only
def statistics_menu():
    run_menu("System Statistics", [
        (("1", "s"), "Summary", _summary_action),
        (("2", "l"), f"Low-stock books (fewer than {LOW_STOCK_THRESHOLD} available)", _low_stock_action),
        (("3", "f"), "Circulation frequency ranking", _frequency_action),
        (("4", "c"), "Generate statistical charts (PNG)", _charts_action),
    ])


# ----- administrator: data import/export --------------------------------
def _export_users_action():
    path = data_io_service.export_users_csv()
    print(f"Users exported to {path} (password hashes excluded)." if path
          else "Export failed. See the log for details.")
    return False


def _export_books_action():
    path = data_io_service.export_books_json()
    print(f"Books exported to {path}." if path else "Export failed. See the log for details.")
    return False


def _import_users_action():
    path = ask("Path to a .json or .csv user file")
    _, message = data_io_service.import_users(path)
    print(message)
    return False


def _import_books_action():
    path = ask("Path to a .json or .csv book file")
    _, message = data_io_service.import_books(path)
    print(message)
    return False


@admin_only
def data_menu():
    run_menu("Data Import / Export", [
        (("1",), "Export user data (CSV)", _export_users_action),
        (("2",), "Export book data (JSON)", _export_books_action),
        (("3",), "Import users (JSON or CSV)", _import_users_action),
        (("4",), "Import books (JSON or CSV)", _import_books_action),
    ])


# ----- administrator: backup --------------------------------------------
def _backup_now_action():
    path = backup_service.backup_database()
    print(f"Backup created: {path}" if path else "Backup failed. See the log for details.")
    return False


def _list_backups_action():
    backups = backup_service.list_backups()
    if not backups:
        print("No backup files found.")
    for path in backups:
        print(path)
    return False


def _restore_action():
    path = ask("Full path of the backup file to restore")
    if not confirm("Restoring will overwrite the current database (a safety backup is made first). Continue"):
        print("Restore cancelled.")
        return False
    if backup_service.restore_database(path):
        print("Database restored successfully. Please restart the system.")
    else:
        print("Restore failed. The file may be missing or invalid. See the log for details.")
    return False


@admin_only
def backup_menu():
    run_menu("Backup & Recovery", [
        (("1", "b"), "Create a backup now", _backup_now_action),
        (("2", "l"), "List backup files", _list_backups_action),
        (("3", "r"), "Restore from a backup file", _restore_action),
    ])


# ----- administrator menu -----------------------------------------------
def admin_menu():
    user = auth_service.current_user
    run_menu(f"Administrator Menu - {user.name}", [
        (("1", "u"), "User management", user_management_menu),
        (("2", "k"), "Book management", book_management_menu),
        (("3", "c"), "Circulation management", circulation_menu),
        (("4", "t"), "System statistics and charts", statistics_menu),
        (("5", "e"), "Data import / export", data_menu),
        (("6", "p"), "Backup and recovery", backup_menu),
        (("7", "f"), "Regular user functions", user_menu),
    ], back_label="Logout", back_keys=("0", "x"))


# ----- main menu ----------------------------------------------------------
def main_menu():
    run_menu("Library Management System - Main Menu", [
        (("1", "l"), "Login", login_flow),
        (("2", "n"), "Register a new account", register_flow),
        (("3", "i"), "System information", system_information),
        (("4", "h"), "Help", show_help),
    ], back_label="Exit system", back_keys=("0", "q"))
