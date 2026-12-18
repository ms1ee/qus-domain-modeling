"""Multi-level command-line menus for the library management system."""

from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import db_manager
from utils.logger import log_error
from utils.validators import validator

CANCEL_TOKEN = "/cancel"
WIDTH = 72
BOOK_LIST_COLUMNS = ["BookId", "BookName", "Auth", "Category", "Publisher",
                     "NumStorage", "NumCanBorrow", "NumBookinged"]
BOOK_DISPLAY = [("Title", "BookName"), ("Book ID", "BookId"), ("Author", "Auth"),
                ("Category", "Category"), ("Publisher", "Publisher"),
                ("Publish date", "PublishTime"), ("Stock", "NumStorage"),
                ("Available", "NumCanBorrow"), ("Reserved", "NumBookinged")]


class ExitApp(Exception):
    """Raised to terminate the whole program."""


class CancelInput(Exception):
    """Raised when the user types /cancel at any prompt."""


# ----- input and output helpers ----------------------------------------------------
def read_input(prompt):
    try:
        raw = input(prompt)
    except EOFError:
        raise ExitApp()
    except KeyboardInterrupt:
        print()
        raise ExitApp()
    value = raw.strip()
    if value.lower() == CANCEL_TOKEN:
        raise CancelInput()
    return value


def print_header(title):
    print("\n" + "=" * WIDTH)
    print(title.center(WIDTH))
    print("=" * WIDTH)


def pause():
    read_input("\nPress Enter to continue...")


def confirm(message):
    answer = read_input(f"  {message} Type 'yes' to confirm: ").lower()
    return answer == "yes"


def ask_valid(prompt, validate, optional=False):
    """Prompt until the validator accepts the input. Optional empty input returns ''."""
    while True:
        value = read_input(prompt)
        if not value and optional:
            return ""
        ok, message = validate(value)
        if ok:
            return value
        print(f"  Invalid input: {message} (type /cancel to abort)")


def _yes_no(value):
    if value.lower() in ("y", "yes", "n", "no"):
        return True, ""
    return False, "Enter y or n."


def _unique_book_id(value):
    ok, message = validator.validate_book_id(value)
    if not ok:
        return False, message
    if book_service.get_book_by_id(value) is not None:
        return False, f"Book ID '{value}' already exists."
    return True, ""


def print_table(rows, columns):
    if not rows:
        print("  (no records found)")
        return

    def cell(row, column):
        value = row.get(column)
        text = "" if value is None else str(value)
        return text if len(text) <= 30 else text[:27] + "..."

    widths = {}
    for column in columns:
        widths[column] = max([len(column)] + [len(cell(row, column)) for row in rows])
    header = "  ".join(column.ljust(widths[column]) for column in columns)
    print("  " + header)
    print("  " + "-" * len(header))
    for row in rows:
        print("  " + "  ".join(cell(row, column).ljust(widths[column]) for column in columns))


def show_book_details(book):
    for label, key in BOOK_DISPLAY:
        value = book.get(key)
        text = "-" if value in (None, "") else str(value)
        print(f"  {label:<13}: {text}")


def run_action(func):
    try:
        func()
    except ExitApp:
        raise
    except CancelInput:
        print("  Operation cancelled.")
    except Exception as exc:  # keep the program running on unexpected errors
        log_error("menu_action", f"{type(exc).__name__}: {exc}")
        print("  An unexpected error occurred. The operation was not completed; "
              "see logs/system.log for details.")


# ----- generic menu -----------------------------------------------------------------
class Menu:
    def __init__(self, title, items, back_text="Back"):
        self.title = title
        self.items = items  # list of (label, shortcut, callable)
        self.back_text = back_text

    def run(self):
        while True:
            print_header(self.title)
            for index, (label, shortcut, _) in enumerate(self.items, start=1):
                print(f"  {index}. {label}  [{shortcut}]")
            print(f"  0. {self.back_text}  [0 / b]")
            print("  Shortcuts: h = help, q = quit the program")
            try:
                choice = read_input("Select an option: ").lower()
            except CancelInput:
                return
            if choice in ("0", "b"):
                return
            if choice == "q":
                raise ExitApp()
            if choice == "h":
                show_help()
                continue
            selected = None
            for index, (_, shortcut, func) in enumerate(self.items, start=1):
                if choice == str(index) or choice == shortcut:
                    selected = func
                    break
            if selected is None:
                print("  Invalid option. Please try again.")
                continue
            run_action(selected)


# ----- help and system information --------------------------------------------------
def show_help():
    print_header("Help")
    print("  INPUT FORMATS")
    print("    Student ID : 1-20 letters or digits, no spaces or special characters")
    print("    Password   : 6-32 characters")
    print("    Name       : 1-20 characters (Chinese or English)")
    print("    Contact    : optional, up to 30 characters (phone or e-mail)")
    print("    Book ID    : 1-30 characters (letters, digits, '-', '_', '.'), must be unique")
    print("    Dates      : YYYY-MM-DD (e.g. 2024-02-29), must be a valid calendar date")
    print("    Stock      : non-negative whole number")
    print("")
    print("  FUNCTIONS")
    print("    Register     : create a regular user account")
    print("    Login        : log in as a regular user or administrator")
    print("    Borrow       : borrow a book (max 5 for users, 10 for administrators)")
    print(f"    Return       : return a borrowed book (loan period {FILE_PATHS and 30} days)")
    print("    Reserve      : join the queue for a book with no free copies")
    print("    Search       : find books by title, author, category, book ID or publisher")
    print("    Administrator: user, book, circulation and statistics management, data import/export, backups")
    print("")
    print("  SHORTCUT KEYS")
    print("    Menu numbers or the letters shown in brackets, 0 or b = back,")
    print("    h = help, q = quit, /cancel = abort the current input")
    print("")
    print("  NOTES")
    print("    A default administrator account 'admin' (password 'admin123') is created")
    print("    on first run. Please change its password after logging in.")
    pause()


def show_system_info():
    print_header("System Information")
    print(f"  Database mode : {db_mode_manager.current_mode}")
    print(f"  Database file : {db_manager.db_path}")
    print(f"  Connection    : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print("  Tables        :")
    for table, ok in db_manager.check_tables().items():
        print(f"    {table:<10} {'accessible' if ok else 'NOT accessible'}")
    print("  Table structure:")
    for table, columns in db_manager.describe_tables().items():
        print(f"    {table}:")
        for column in columns:
            flags = []
            if column.get("pk"):
                flags.append("PK")
            if column.get("notnull"):
                flags.append("NOT NULL")
            print(f"      {column['name']:<14} {str(column['type']):<14} {' '.join(flags)}")
    overview = stats_service.get_overview()
    print(f"  Books: {overview['total_books']}   Users: {overview['total_users']}   "
          f"Loans: {overview['current_loans']}   Reservations: {overview['current_reservations']}")
    print(f"  Log file      : {FILE_PATHS['log_file']}")
    print(f"  Charts folder : {FILE_PATHS['charts_dir']}")
    print(f"  Backup folder : {FILE_PATHS['backup_dir']}")
    pause()


# ----- authentication flows ---------------------------------------------------------
def login_flow():
    print_header("Login")
    student_id = read_input("Student ID: ")
    password = read_input("Password: ")
    ok, message = auth_service.login(student_id, password)
    print("  " + message)
    if not ok:
        return
    try:
        if auth_service.is_admin():
            admin_menu()
        else:
            user_menu()
    finally:
        auth_service.logout()


def register_flow():
    print_header("New User Registration")
    student_id = ask_valid("Student ID (1-20 letters/digits): ", validator.validate_student_id)
    name = ask_valid("Name (1-20 characters): ", validator.validate_name)
    password = ask_valid("Password (6-32 characters): ", validator.validate_password)
    tel = ask_valid("Contact phone/e-mail (optional, Enter to skip): ",
                    validator.validate_tel, optional=True)
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    print("  " + message)


# ----- main menu --------------------------------------------------------------------
def run_main_menu():
    Menu("Library Management System - Main Menu", [
        ("Login", "l", login_flow),
        ("Register a new account", "r", register_flow),
        ("System information", "i", show_system_info),
        ("Help", "?", show_help),
    ], back_text="Exit system").run()


# ----- regular user menu ------------------------------------------------------------
def _current_student_id():
    user = auth_service.current_user
    return user["StudentId"] if user else None


def borrow_action():
    book_id = ask_valid("Book ID: ", validator.validate_book_id)
    ok, message = borrow_service.borrow_book(_current_student_id(), book_id)
    print("  " + message)


def return_action():
    book_id = ask_valid("Book ID to return: ", validator.validate_book_id)
    ok, message = borrow_service.return_book(_current_student_id(), book_id)
    print("  " + message)


def reserve_action():
    book_id = ask_valid("Book ID to reserve: ", validator.validate_book_id)
    ok, message = borrow_service.reserve_book(_current_student_id(), book_id)
    print("  " + message)


def book_status_action():
    book_id = ask_valid("Book ID: ", validator.validate_book_id)
    status = book_service.get_book_status(book_id)
    if status is None:
        print("  Book not found.")
        return
    show_book_details(status["book"])
    print("\n  Current borrowers:")
    print_table(status["borrowers"], ["StudentId", "BorrowTime"])
    print("\n  Reservation queue:")
    print_table(status["queue"], ["QueuePosition", "StudentId"])


def _print_history(history):
    print("  Currently borrowed:")
    print_table(history["borrowed"], ["BookId", "BookName", "BorrowTime", "DueDate", "Overdue"])
    print("\n  Reservations:")
    print_table(history["reservations"], ["BookId", "BookName", "BookingState"])
    print("\n  Returned (past records):")
    print_table(history["returned"], ["BookId", "BookName", "BorrowTime", "ReturnTime"])


def my_history_action():
    history = borrow_service.get_user_history(_current_student_id())
    _print_history(history)


def change_password_action():
    old_password = read_input("Current password: ")
    new_password = ask_valid("New password (6-32 characters): ", validator.validate_password)
    repeat = read_input("Confirm new password: ")
    if new_password != repeat:
        print("  The passwords do not match.")
        return
    ok, message = auth_service.change_password(old_password, new_password)
    print("  " + message)


def _run_search(label, func):
    keyword = read_input(f"  Enter {label}: ")
    if not keyword:
        print("  Keyword cannot be empty.")
        return
    rows = func(keyword)
    print_table(rows, BOOK_LIST_COLUMNS)
    print(f"  {len(rows)} book(s) found.")


def book_search_menu():
    Menu("Book Search", [
        ("Search by title (fuzzy match)", "t",
         lambda: _run_search("title keyword", book_service.search_by_title)),
        ("Search by author (exact match)", "a",
         lambda: _run_search("author name", book_service.search_by_author)),
        ("Search by category", "c",
         lambda: _run_search("category", book_service.search_by_category)),
        ("Search by book ID (exact match)", "i",
         lambda: _run_search("book ID", book_service.search_by_book_id)),
        ("Search by publisher", "p",
         lambda: _run_search("publisher", book_service.search_by_publisher)),
    ], back_text="Back").run()


def user_menu():
    Menu("Regular User Menu", [
        ("Borrow a book", "o", borrow_action),
        ("Return a book", "r", return_action),
        ("Reserve a book", "v", reserve_action),
        ("Search books", "s", book_search_menu),
        ("Book status", "t", book_status_action),
        ("My circulation history", "m", my_history_action),
        ("Change password", "p", change_password_action),
    ], back_text="Logout").run()


# ----- administrator menus ----------------------------------------------------------
def admin_menu():
    Menu("Administrator Menu", [
        ("User management", "u", user_management_menu),
        ("Book management", "k", book_management_menu),
        ("Circulation management", "c", circulation_menu),
        ("System statistics", "a", statistics_menu),
        ("Data import/export and backup", "d", data_menu),
        ("Regular user functions", "f", user_menu),
    ], back_text="Logout").run()


def user_management_menu():
    Menu("User Management", [
        ("List all users", "l", list_users_action),
        ("Add a user", "n", add_user_action),
        ("Update user information", "e", update_user_action),
        ("Change user role (admin / regular)", "g", change_role_action),
        ("Delete a user", "x", delete_user_action),
    ], back_text="Back").run()


def list_users_action():
    users = user_service.get_all_users()
    print_table(users, ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"])
    print(f"  Total users: {len(users)}")


def add_user_action():
    print_header("Add a User")
    student_id = ask_valid("Student ID: ", validator.validate_student_id)
    name = ask_valid("Name: ", validator.validate_name)
    password = ask_valid("Password (6-32 characters): ", validator.validate_password)
    tel = ask_valid("Contact (optional): ", validator.validate_tel, optional=True)
    admin_answer = ask_valid("Administrator? (y/n): ", _yes_no).lower()
    is_admin = 1 if admin_answer in ("y", "yes") else 0
    ok, message = user_service.create_user(student_id, name, password, tel or None, is_admin=is_admin)
    print("  " + message)


def update_user_action():
    student_id = ask_valid("Student ID to update: ", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("  User not found.")
        return
    print_table([user], ["StudentId", "Name", "IsAdmin", "tel"])
    name = ask_valid("New name (Enter to keep): ", validator.validate_name, optional=True)
    password = ask_valid("New password (Enter to keep): ", validator.validate_password, optional=True)
    tel_raw = read_input("New contact (Enter to keep, '-' to clear): ")
    tel = None
    if tel_raw == "-":
        tel = ""
    elif tel_raw:
        ok, message = validator.validate_tel(tel_raw)
        if not ok:
            print(f"  Invalid input: {message}")
            return
        tel = tel_raw
    ok, message = user_service.update_user(
        student_id,
        name=name or None,
        password=password or None,
        tel=tel,
    )
    print("  " + message)


def change_role_action():
    student_id = ask_valid("Student ID: ", validator.validate_student_id)
    answer = ask_valid("Set administrator role? (y/n): ", _yes_no).lower()
    acting = _current_student_id()
    ok, message = user_service.set_user_role(student_id, answer in ("y", "yes"),
                                             acting_student_id=acting)
    print("  " + message)


def delete_user_action():
    student_id = ask_valid("Student ID to delete: ", validator.validate_student_id)
    if user_service.get_user_by_id(student_id) is None:
        print("  User not found.")
        return
    if not confirm(f"Delete user '{student_id}' permanently?"):
        print("  Deletion cancelled.")
        return
    ok, message = user_service.delete_user(student_id, acting_student_id=_current_student_id())
    print("  " + message)


def book_management_menu():
    Menu("Book Management", [
        ("Add a book", "a", add_book_action),
        ("List all books", "l", list_books_action),
        ("Update book information", "e", update_book_action),
        ("Delete a book", "x", delete_book_action),
        ("Search books", "s", book_search_menu),
        ("Book status", "t", book_status_action),
    ], back_text="Back").run()


def add_book_action():
    print_header("Add a New Book")
    title = ask_valid("Title (1-30 characters): ", validator.validate_book_name)
    book_id = ask_valid("Book ID (unique, 1-30 characters): ", _unique_book_id)
    author = ask_valid("Author (1-20 characters): ", validator.validate_author)
    category = ask_valid("Category (optional, max 10): ", validator.validate_category, optional=True)
    publisher = ask_valid("Publisher (optional, max 30): ", validator.validate_publisher, optional=True)
    publish_date = ask_valid("Publication date YYYY-MM-DD (optional): ",
                             validator.validate_optional_date, optional=True)
    stock = ask_valid("Stock quantity (non-negative integer): ", validator.validate_non_negative_int)
    ok, message = book_service.add_book(title, book_id, author, category or None,
                                        publisher or None, publish_date or None, int(stock))
    print("  " + message)


def list_books_action():
    books = book_service.get_all_books()
    print_table(books, BOOK_LIST_COLUMNS)
    print(f"  Total books: {len(books)}")


def update_book_action():
    book_id = ask_valid("Book ID to update: ", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  Book not found.")
        return
    show_book_details(book)
    print("\n  Fields: 1 Title, 2 Author, 3 Category, 4 Publisher, 5 Publication date, 6 Stock")
    choice = read_input("  Select field to update (Enter to cancel): ")
    if not choice:
        return
    mapping = {
        "1": ("BookName", validator.validate_book_name, False),
        "2": ("Auth", validator.validate_author, False),
        "3": ("Category", validator.validate_category, True),
        "4": ("Publisher", validator.validate_publisher, True),
        "5": ("PublishTime", validator.validate_optional_date, True),
        "6": ("NumStorage", validator.validate_non_negative_int, False),
    }
    if choice not in mapping:
        print("  Invalid field selection.")
        return
    column, validate, optional = mapping[choice]
    value = ask_valid("New value: ", validate, optional=optional)
    if column == "NumStorage":
        value = int(value)
    ok, message = book_service.update_book(book_id, {column: value if value != "" else None})
    print("  " + message)


def delete_book_action():
    book_id = ask_valid("Book ID to delete: ", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  Book not found.")
        return
    print(f"  Book: {book['BookName']} ({book['BookId']})")
    if not confirm("Delete this book permanently?"):
        print("  Deletion cancelled.")
        return
    ok, message = book_service.delete_book(book_id)
    print("  " + message)


def circulation_menu():
    Menu("Circulation Management", [
        ("List all active loans", "l", list_loans_action),
        ("View a user's circulation history", "v", admin_history_action),
        ("Process a return on behalf of a user", "f", admin_return_action),
        ("Book status and reservation queue", "t", book_status_action),
    ], back_text="Back").run()


def list_loans_action():
    loans = borrow_service.list_active_loans()
    print_table(loans, ["StudentId", "BookId", "BookName", "BorrowTime"])
    print(f"  Active loans: {len(loans)}")


def admin_history_action():
    student_id = ask_valid("Student ID: ", validator.validate_student_id)
    _print_history(borrow_service.get_user_history(student_id))


def admin_return_action():
    student_id = ask_valid("Student ID: ", validator.validate_student_id)
    book_id = ask_valid("Book ID: ", validator.validate_book_id)
    ok, message = borrow_service.admin_return_book(student_id, book_id)
    print("  " + message)


def statistics_menu():
    Menu("System Statistics", [
        ("Overview (books, users, loans, reservations)", "o", stats_overview_action),
        (f"Books with stock below {LOW_STOCK_THRESHOLD}", "w", low_stock_action),
        ("Circulation frequency ranking", "f", circulation_frequency_action),
        ("Generate statistical charts (PNG)", "g", generate_charts_action),
    ], back_text="Back").run()


def stats_overview_action():
    overview = stats_service.get_overview()
    print(f"  Total books        : {overview['total_books']}")
    print(f"  Total users        : {overview['total_users']}")
    print(f"  Current loans      : {overview['current_loans']}")
    print(f"  Current reservations: {overview['current_reservations']}")


def low_stock_action():
    rows = stats_service.get_low_stock_books()
    print(f"  Books with stock quantity below {LOW_STOCK_THRESHOLD}:")
    print_table(rows, ["BookId", "BookName", "NumStorage"])


def circulation_frequency_action():
    rows = stats_service.get_circulation_frequency()
    print_table(rows, ["BookId", "BookName", "TimesCirculated"])


def generate_charts_action():
    paths = stats_service.generate_charts()
    if not paths:
        print("  No charts were generated (not enough data or a chart error occurred).")
        return
    for path in paths:
        print(f"  Chart saved: {path}")


def data_menu():
    Menu("Data Import/Export and Backup", [
        ("Export user data (CSV)", "u", export_users_action),
        ("Export book data (JSON)", "k", export_books_action),
        ("Import data file (JSON or CSV)", "i", import_action),
        ("Create a backup now", "c", create_backup_action),
        ("Restore database from backup", "r", restore_action),
        ("List backup files", "l", list_backups_action),
        ("Automatic backup on/off", "a", auto_backup_action),
    ], back_text="Back").run()


def export_users_action():
    path = read_input("  Output file (Enter for default location): ")
    ok, message = data_io_service.export_users_csv(path or None)
    print("  " + message)


def export_books_action():
    path = read_input("  Output file (Enter for default location): ")
    ok, message = data_io_service.export_books_json(path or None)
    print("  " + message)


def import_action():
    path = read_input("  Path to a .json or .csv file: ")
    if not path:
        print("  No file given.")
        return
    ok, message = data_io_service.import_data_file(path)
    print("  " + message)


def create_backup_action():
    path = backup_service.create_backup()
    print(f"  Backup created: {path}" if path else "  Backup failed. See logs/system.log.")


def restore_action():
    backups = backup_service.list_backups()
    if backups:
        print("  Available backups (newest first):")
        for index, path in enumerate(backups[:10], start=1):
            print(f"    {index}. {path}")
    else:
        print("  No backups found in the backup folder.")
    choice = read_input("  Enter a backup path or number (Enter = latest): ")
    path = None
    if choice.isdigit() and backups and 1 <= int(choice) <= min(10, len(backups)):
        path = backups[int(choice) - 1]
    elif choice:
        path = choice
    if not confirm("Restoring replaces the current database. Continue?"):
        print("  Restore cancelled.")
        return
    ok, message = backup_service.restore_backup(path)
    print("  " + message)


def list_backups_action():
    backups = backup_service.list_backups()
    if not backups:
        print("  No backup files found.")
        return
    for path in backups:
        print(f"  {path}")


def auto_backup_action():
    if backup_service.is_auto_backup_running():
        print("  Automatic backup is currently running.")
        if confirm("Stop automatic backup?"):
            backup_service.stop_auto_backup()
            print("  Automatic backup stopped.")
    else:
        if backup_service.start_auto_backup():
            print("  Automatic backup started (periodic interval configured in settings).")
        else:
            print("  Automatic backup could not be started.")
