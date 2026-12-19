"""Multi-level command-line menus with role-based access control."""
import getpass

from config.settings import FILE_PATHS, LOW_STOCK_THRESHOLD, MAX_BORROW_LIMIT, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.import_export_service import import_export_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.database import db_manager
from utils.validators import validator

HELP_KEYS = ("h", "help", "?")
CANCEL_WORD = "cancel"
CLEAR_MARK = "-"

BOOK_COLUMNS = ["BookId", "BookName", "Auth", "Category", "Publisher",
                "PublishTime", "NumStorage", "NumCanBorrow", "NumBookinged"]

HELP_TEXTS = {
    "1": ("INPUT FORMAT INSTRUCTIONS", [
        "Student ID : letters and digits only, 1-20 characters.",
        "Name       : 1-20 characters; Chinese/English letters, digits, spaces, . ' -",
        "Password   : required, up to 64 characters (stored as an MD5 hash).",
        "Contact    : optional, up to 30 characters, phone number or email.",
        "Book ID    : letters, digits and hyphens, 1-30 characters (ISBN recommended).",
        "Title      : 1-30 characters; Author: 1-20; Publisher: up to 30 (no < > or control characters).",
        "Category   : optional, up to 10 characters.",
        "Dates      : YYYY-MM-DD, e.g. 2024-03-15.",
        "Stock      : non-negative whole number.",
        "Import     : .json (list of records) or .csv with a header row, UTF-8 encoding.",
    ]),
    "2": ("FUNCTION DESCRIPTIONS", [
        "Borrow      : borrow an available copy (max %d books, %d-day loan period)." % (MAX_BORROW_LIMIT, LOAN_PERIOD_DAYS),
        "Return      : return a book you currently borrow; queued reservations are served automatically.",
        "Reserve     : join the queue for a book that has no copies on the shelf.",
        "Search      : fuzzy title search and exact author/category/publisher/book ID filters.",
        "History     : shows current loans (with overdue flag), reservations and past records.",
        "Admin       : user accounts, book catalogue, circulation monitor, statistics and charts,",
        "              import/export, backup and restore.",
    ]),
    "3": ("SHORTCUT KEYS", [
        "h       : show help in any menu",
        "0       : go back to the previous menu (or log out / exit)",
        "cancel  : abort the current form",
        "Enter   : skip an optional field",
        "-       : clear an optional field while updating a record",
        "yes     : confirm a critical operation (deleting users or books, restoring backups)",
    ]),
}


def print_header(title):
    print("\n" + "=" * 60)
    print(f" {title}")
    print("=" * 60)


def print_menu(title, options, back_label):
    print_header(title)
    for key, label in options:
        print(f"  {key}. {label}")
    print(f"  0. {back_label}")
    print("  h. Help (instructions and shortcut keys)")


def print_table(rows, columns):
    if not rows:
        print("No records found.")
        return
    widths = {column: len(str(column)) for column in columns}
    rendered = []
    for row in rows:
        line = []
        for column in columns:
            value = "" if row.get(column) is None else str(row.get(column))
            if len(value) > 40:
                value = value[:37] + "..."
            widths[column] = max(widths[column], len(value))
            line.append(value)
        rendered.append(line)
    header = " | ".join(str(column).ljust(widths[column]) for column in columns)
    print(header)
    print("-" * len(header))
    for line in rendered:
        print(" | ".join(value.ljust(widths[column]) for value, column in zip(line, columns)))


def show_shortcuts():
    print("\nShortcut keys: h = help | 0 = back / logout | cancel = abort the form |")
    print("               Enter = skip optional field | - = clear field when updating | yes = confirm")


def read_choice(valid_keys):
    while True:
        raw = input("Select an option: ").strip().lower()
        if raw in HELP_KEYS:
            show_shortcuts()
            continue
        if raw in valid_keys:
            return raw
        print("Invalid option. Enter a number from the menu, or 'h' for help.")


def ask(prompt, check=None, optional=False):
    """Ask for text. Returns the text, '' for a skipped optional field, or None if cancelled."""
    hint = " (Enter to skip)" if optional else ""
    while True:
        raw = input(f"{prompt}{hint} [type 'cancel' to abort]: ").strip()
        if raw.lower() == CANCEL_WORD:
            return None
        if raw == "" and optional:
            return ""
        if check is None:
            if raw:
                return raw
            print("Error: this field cannot be empty.")
            continue
        ok, msg = check(raw)
        if ok:
            return raw
        print(f"Error: {msg}")


def clearable(check):
    """Wrap a validator so that '-' (clear mark) is accepted."""
    def inner(value):
        if value == CLEAR_MARK:
            return True, ""
        return check(value)
    return inner


def keep_or_value(raw):
    """None keeps the current value, '' clears it, anything else replaces it."""
    if raw == "":
        return None
    if raw == CLEAR_MARK:
        return ""
    return raw


def ask_password(prompt):
    while True:
        raw = getpass.getpass(f"{prompt}: ")
        ok, msg = validator.validate_password(raw)
        if ok:
            return raw
        print(f"Error: {msg}")


def ask_new_password():
    while True:
        first = ask_password("New password")
        second = getpass.getpass("Confirm password: ")
        if first == second:
            return first
        print("Error: passwords do not match. Try again.")


def confirm(message):
    return input(f"{message} Type 'yes' to confirm: ").strip().lower() in ("yes", "y")


def _require_login():
    if not auth_service.is_logged_in():
        print("Access denied: please log in first.")
        return False
    return True


def _require_admin():
    if not auth_service.is_admin():
        print("Access denied: administrator privileges are required.")
        return False
    return True


# ---------------------------------------------------------------- main menu

def run_main_menu():
    while True:
        print_menu("LIBRARY MANAGEMENT SYSTEM", [
            ("1", "Login"),
            ("2", "Register new account"),
            ("3", "System information"),
            ("4", "Help"),
        ], "Exit system")
        choice = read_choice(("0", "1", "2", "3", "4"))
        if choice == "1":
            login_flow()
        elif choice == "2":
            register_flow()
        elif choice == "3":
            show_system_info()
        elif choice == "4":
            help_menu()
        else:
            print("Thank you for using the Library Management System. Goodbye!")
            return


def login_flow():
    print_header("LOGIN")
    student_id = ask("Student ID", validator.validate_student_id)
    if student_id is None:
        return
    password = getpass.getpass("Password: ")
    ok, message = auth_service.login(student_id, password)
    print(message)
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
    print_header("USER REGISTRATION")
    student_id = ask("Student ID (letters and digits)", validator.validate_student_id)
    if student_id is None:
        return
    name = ask("Name", validator.validate_name)
    if name is None:
        return
    password = ask_new_password()
    tel = ask("Contact (phone or email)", validator.validate_contact, optional=True)
    if tel is None:
        return
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    print(message)


def show_system_info():
    print_header("SYSTEM INFORMATION")
    print("Database mode : SQLite")
    print(f"Database file : {db_manager.db_path}")
    connected = db_manager.test_connection()
    print("Connection    : " + ("OK" if connected else "FAILED"))
    print(f"Log file      : {FILE_PATHS['log_file']}")
    print(f"Charts folder : {FILE_PATHS['charts_dir']}")
    print(f"Backup folder : {FILE_PATHS['backup_dir']}")
    if connected:
        for table, columns in db_manager.describe_tables().items():
            print(f"\nTable '{table}':")
            print_table(columns, ["name", "type", "notnull", "pk"])
        overview = stats_service.get_overview()
        print("\nCurrent figures:")
        for key, value in overview.items():
            print(f"  {key.replace('_', ' ').capitalize()}: {value}")


def help_menu():
    while True:
        print_menu("HELP", [("1", "Input format instructions"),
                            ("2", "Function descriptions"),
                            ("3", "Shortcut keys")], "Back")
        choice = read_choice(("0", "1", "2", "3"))
        if choice == "0":
            return
        title, lines = HELP_TEXTS[choice]
        print_header(title)
        for line in lines:
            print("  " + line)


# ---------------------------------------------------------------- user menus

def user_menu():
    if not _require_login():
        return
    while True:
        user = auth_service.current_user
        print_menu(f"USER MENU - {user['Name']} ({user['StudentId']})", [
            ("1", "Borrow a book"),
            ("2", "Return a book"),
            ("3", "Reserve a book"),
            ("4", "Cancel a reservation"),
            ("5", "My circulation history"),
            ("6", "Search books"),
            ("7", "Book status"),
        ], "Logout / back")
        choice = read_choice(("0", "1", "2", "3", "4", "5", "6", "7"))
        if choice == "0":
            return
        if choice == "1":
            borrow_flow()
        elif choice == "2":
            return_flow()
        elif choice == "3":
            reserve_flow()
        elif choice == "4":
            cancel_reservation_flow()
        elif choice == "5":
            history_flow()
        elif choice == "6":
            search_books_flow()
        elif choice == "7":
            book_status_flow()


def _current_sid():
    return auth_service.current_user["StudentId"]


def borrow_flow():
    if not _require_login():
        return
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    print(borrow_service.borrow_book(_current_sid(), book_id)[1])


def return_flow():
    if not _require_login():
        return
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    print(borrow_service.return_book(_current_sid(), book_id)[1])


def reserve_flow():
    if not _require_login():
        return
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    print(borrow_service.reserve_book(_current_sid(), book_id)[1])


def cancel_reservation_flow():
    if not _require_login():
        return
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    print(borrow_service.cancel_reservation(_current_sid(), book_id)[1])


def history_flow():
    if not _require_login():
        return
    history = borrow_service.get_user_history(_current_sid())
    print("\n-- Currently borrowed --")
    print_table(history["current"], ["BookId", "BookName", "BorrowTime", "DueDate", "Overdue"])
    print("\n-- Reservations --")
    print_table(history["reservations"], ["BookId", "BookName", "BookingState"])
    print("\n-- Past records --")
    print_table(history["past"], ["BookId", "BookName", "BorrowTime", "ReturnTime"])


def search_books_flow():
    print_header("BOOK SEARCH")
    print("Leave a field empty to skip it. Filled fields are combined with AND.")
    title = ask("Title keyword (fuzzy)", clearable(validator.validate_book_title), optional=True)
    if title is None:
        return
    author = ask("Author (exact)", validator.validate_author, optional=True)
    if author is None:
        return
    category = ask("Category (exact)", validator.validate_category, optional=True)
    if category is None:
        return
    publisher = ask("Publisher (exact)", validator.validate_publisher, optional=True)
    if publisher is None:
        return
    book_id = ask("Book ID (exact)", validator.validate_book_id, optional=True)
    if book_id is None:
        return
    rows = book_service.search_books(
        title=title or None, author=author or None, category=category or None,
        book_id=book_id or None, publisher=publisher or None,
    )
    print_table(rows, BOOK_COLUMNS)


def book_status_flow():
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    info = borrow_service.get_book_circulation(book_id)
    book = info["book"]
    if book is None:
        print("Book not found.")
        return
    print_header(f"BOOK STATUS - {book['BookName']}")
    for column in BOOK_COLUMNS:
        print(f"  {column}: {book.get(column)}")
    print("\n-- Current loans --")
    print_table(info["loans"], ["StudentId", "BorrowTime"])
    print("\n-- Reservation queue --")
    print_table(info["queue"], ["StudentId", "BookingState"])


# ---------------------------------------------------------------- admin menus

def admin_menu():
    if not _require_admin():
        return
    while True:
        print_menu(f"ADMINISTRATOR MENU - {auth_service.current_user['Name']}", [
            ("1", "User management"),
            ("2", "Book management"),
            ("3", "Circulation management"),
            ("4", "System statistics and charts"),
            ("5", "Data import / export"),
            ("6", "Backup and recovery"),
            ("7", "Regular user functions"),
        ], "Logout")
        choice = read_choice(("0", "1", "2", "3", "4", "5", "6", "7"))
        if choice == "0":
            return
        if not _require_admin():
            return
        if choice == "1":
            user_management_menu()
        elif choice == "2":
            book_management_menu()
        elif choice == "3":
            circulation_menu()
        elif choice == "4":
            statistics_menu()
        elif choice == "5":
            import_export_menu()
        elif choice == "6":
            backup_menu()
        elif choice == "7":
            user_menu()


def user_management_menu():
    if not _require_admin():
        return
    while True:
        print_menu("USER MANAGEMENT", [
            ("1", "List all users"),
            ("2", "Add user"),
            ("3", "Update user"),
            ("4", "Delete user"),
            ("5", "Change user privilege level"),
        ], "Back")
        choice = read_choice(("0", "1", "2", "3", "4", "5"))
        if choice == "0":
            return
        if not _require_admin():
            return
        if choice == "1":
            print_table(user_service.get_all_users(), ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"])
        elif choice == "2":
            add_user_flow()
        elif choice == "3":
            update_user_flow()
        elif choice == "4":
            delete_user_flow()
        elif choice == "5":
            change_role_flow()


def add_user_flow():
    student_id = ask("New student ID", validator.validate_student_id)
    if student_id is None:
        return
    name = ask("Name", validator.validate_name)
    if name is None:
        return
    password = ask_new_password()
    tel = ask("Contact", validator.validate_contact, optional=True)
    if tel is None:
        return
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    print(message)
    if ok and input("Grant administrator privileges? [y/N]: ").strip().lower() in ("y", "yes"):
        print(user_service.set_user_role(student_id, True)[1])


def update_user_flow():
    student_id = ask("Student ID of the user to update", validator.validate_student_id)
    if student_id is None:
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("User not found.")
        return
    print(f"Current: name={user['Name']}, contact={user.get('tel')}, admin={user['IsAdmin']}")
    name = ask("New name (Enter to keep)", validator.validate_name, optional=True)
    if name is None:
        return
    password = getpass.getpass("New password (Enter to keep): ")
    if password:
        ok, msg = validator.validate_password(password)
        if not ok:
            print(f"Error: {msg}")
            return
    tel = ask("New contact (Enter to keep, '-' to clear)", clearable(validator.validate_contact), optional=True)
    if tel is None:
        return
    print(user_service.update_user(
        student_id,
        name=name or None,
        password=password or None,
        tel=None if tel == "" else ("" if tel == CLEAR_MARK else tel),
    )[1])


def delete_user_flow():
    student_id = ask("Student ID of the user to delete", validator.validate_student_id)
    if student_id is None:
        return
    if student_id == _current_sid():
        print("You cannot delete the account you are logged in with.")
        return
    if not confirm(f"Delete user {student_id}? This also removes their circulation records."):
        print("Deletion cancelled.")
        return
    print(user_service.delete_user(student_id)[1])


def change_role_flow():
    student_id = ask("Student ID", validator.validate_student_id)
    if student_id is None:
        return
    role = ask("New role: 1 = administrator, 0 = regular user", lambda v: (v in ("0", "1"), "Enter 0 or 1."))
    if role is None:
        return
    if student_id == _current_sid() and role == "0":
        print("You cannot remove your own administrator privileges.")
        return
    print(user_service.set_user_role(student_id, role == "1")[1])


def book_management_menu():
    if not _require_admin():
        return
    while True:
        print_menu("BOOK MANAGEMENT", [
            ("1", "List all books"),
            ("2", "Add book"),
            ("3", "Update book"),
            ("4", "Delete book"),
            ("5", "Search books"),
            ("6", "Book status"),
        ], "Back")
        choice = read_choice(("0", "1", "2", "3", "4", "5", "6"))
        if choice == "0":
            return
        if not _require_admin():
            return
        if choice == "1":
            print_table(book_service.get_all_books(), BOOK_COLUMNS)
        elif choice == "2":
            add_book_flow()
        elif choice == "3":
            update_book_flow()
        elif choice == "4":
            delete_book_flow()
        elif choice == "5":
            search_books_flow()
        elif choice == "6":
            book_status_flow()


def add_book_flow():
    title = ask("Title", validator.validate_book_title)
    if title is None:
        return
    book_id = ask("Book ID (ISBN recommended)", validator.validate_book_id)
    if book_id is None:
        return
    author = ask("Author", validator.validate_author)
    if author is None:
        return
    category = ask("Category", validator.validate_category, optional=True)
    if category is None:
        return
    publisher = ask("Publisher", validator.validate_publisher, optional=True)
    if publisher is None:
        return
    publish_time = ask("Publication date (YYYY-MM-DD)", validator.validate_publish_time, optional=True)
    if publish_time is None:
        return
    stock = ask("Stock quantity", validator.validate_stock)
    if stock is None:
        return
    print(book_service.add_book(title, book_id, author, category or None,
                                publisher or None, publish_time or None, int(stock))[1])


def update_book_flow():
    book_id = ask("Book ID to update", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("Book not found.")
        return
    print(f"Current: {book['BookName']} by {book['Auth']}, stock={book['NumStorage']}, "
          f"available={book['NumCanBorrow']}")
    title = ask("New title (Enter to keep)", validator.validate_book_title, optional=True)
    if title is None:
        return
    author = ask("New author (Enter to keep)", validator.validate_author, optional=True)
    if author is None:
        return
    category = ask("New category (Enter keep, '-' clear)", clearable(validator.validate_category), optional=True)
    if category is None:
        return
    publisher = ask("New publisher (Enter keep, '-' clear)", clearable(validator.validate_publisher), optional=True)
    if publisher is None:
        return
    publish_time = ask("New publication date (Enter keep, '-' clear)",
                       clearable(validator.validate_publish_time), optional=True)
    if publish_time is None:
        return
    stock = ask("New stock quantity (Enter to keep)", validator.validate_stock, optional=True)
    if stock is None:
        return
    print(book_service.update_book(
        book_id,
        book_name=title or None,
        auth=author or None,
        category=keep_or_value(category),
        publisher=keep_or_value(publisher),
        publish_time=keep_or_value(publish_time),
        num_storage=stock or None,
    )[1])


def delete_book_flow():
    book_id = ask("Book ID to delete", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("Book not found.")
        return
    if not confirm(f"Delete '{book['BookName']}' ({book_id})? Its circulation history will be removed."):
        print("Deletion cancelled.")
        return
    print(book_service.delete_book(book_id)[1])


def circulation_menu():
    if not _require_admin():
        return
    while True:
        print_menu("CIRCULATION MANAGEMENT", [
            ("1", "List active loans"),
            ("2", "Reservation queue for a book (or all)"),
        ], "Back")
        choice = read_choice(("0", "1", "2"))
        if choice == "0":
            return
        if not _require_admin():
            return
        if choice == "1":
            print_table(borrow_service.list_active_loans(), ["StudentId", "BookId", "BookName", "BorrowTime"])
        elif choice == "2":
            book_id = ask("Book ID (Enter for all books)", validator.validate_book_id, optional=True)
            if book_id is None:
                return
            print_table(borrow_service.list_reservations(book_id or None),
                        ["StudentId", "BookId", "BookName", "BookingState"])


def statistics_menu():
    if not _require_admin():
        return
    while True:
        print_menu("SYSTEM STATISTICS", [
            ("1", "Overview (totals, loans, reservations)"),
            ("2", f"Low-stock books (fewer than {LOW_STOCK_THRESHOLD} copies)"),
            ("3", "Circulation frequency"),
            ("4", "Generate charts (PNG in data/charts)"),
            ("5", "Clean up old chart files"),
        ], "Back")
        choice = read_choice(("0", "1", "2", "3", "4", "5"))
        if choice == "0":
            return
        if not _require_admin():
            return
        if choice == "1":
            for key, value in stats_service.get_overview().items():
                print(f"  {key.replace('_', ' ').capitalize()}: {value}")
        elif choice == "2":
            print_table(stats_service.get_low_stock_books(), ["BookName", "BookId", "NumStorage"])
        elif choice == "3":
            print_table(stats_service.get_circulation_frequency(), ["BookId", "BookName", "times"])
        elif choice == "4":
            paths = stats_service.generate_charts()
            if not paths:
                print("No data available to chart, or chart generation failed.")
            for path in paths:
                print(f"Chart saved: {path}")
        elif choice == "5":
            print(f"Removed {chart_generator.clear_old_charts()} old chart file(s).")


def import_export_menu():
    if not _require_admin():
        return
    while True:
        print_menu("DATA IMPORT / EXPORT", [
            ("1", "Export users (CSV, no passwords)"),
            ("2", "Export books (JSON)"),
            ("3", "Import books (JSON or CSV)"),
            ("4", "Import users (JSON or CSV)"),
        ], "Back")
        choice = read_choice(("0", "1", "2", "3", "4"))
        if choice == "0":
            return
        if not _require_admin():
            return
        if choice == "1":
            path = import_export_service_result(import_export_service.export_users_csv())
            print(path)
        elif choice == "2":
            path = import_export_service_result(import_export_service.export_books_json())
            print(path)
        elif choice in ("3", "4"):
            file_path = ask("Path to the JSON or CSV file")
            if file_path is None:
                continue
            file_path = file_path.strip('"').strip("'")
            if choice == "3":
                print(import_export_service.import_books(file_path)[1])
            else:
                print(import_export_service.import_users(file_path)[1])


def import_export_service_result(path):
    if path:
        return f"Export saved to: {path}"
    return "Export failed. Check the system log for details."


def backup_menu():
    if not _require_admin():
        return
    while True:
        print_menu("BACKUP AND RECOVERY", [
            ("1", "Back up database now"),
            ("2", "List backup files"),
            ("3", "Restore database from a backup"),
        ], "Back")
        choice = read_choice(("0", "1", "2", "3"))
        if choice == "0":
            return
        if not _require_admin():
            return
        if choice == "1":
            path = backup_service.backup_database()
            print(f"Backup saved to: {path}" if path else "Backup failed. See the system log.")
        elif choice == "2":
            backups = backup_service.list_backups()
            if not backups:
                print("No backup files found.")
            for item in backups:
                print("  " + item)
        elif choice == "3":
            path = ask("Full path of the backup file to restore")
            if path is None:
                continue
            if not confirm("Restoring overwrites the current database."):
                print("Restore cancelled.")
                continue
            if backup_service.restore_database(path.strip('"').strip("'")):
                print("Database restored successfully.")
            else:
                print("Restore failed. The file may be missing or not a library backup.")
