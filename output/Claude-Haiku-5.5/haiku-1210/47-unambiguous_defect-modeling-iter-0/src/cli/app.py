"""Interactive command-line application: main, user and administrator menus."""
from cli.console import (
    BACK,
    CancelInput,
    ExitProgram,
    MenuItem,
    ask,
    ask_optional_password,
    ask_password,
    ask_update,
    confirm,
    print_result,
    print_section,
    print_table,
    print_title,
    run_menu,
)
from config.database_mode import db_mode_manager
from config.settings import (
    ADMIN_BORROW_LIMIT,
    FILE_PATHS,
    LOAN_PERIOD_DAYS,
    USER_BORROW_LIMIT,
)
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.search_service import search_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.database import db_manager, init_database
from utils.logger import log_error, log_system_event
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"),
    ("Category", "Category"), ("Publisher", "Publisher"), ("PublishTime", "Publish date"),
    ("NumStorage", "Stock"), ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved"),
]
USER_COLUMNS = [
    ("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
    ("tel", "Contact"), ("CreateTime", "Created"),
]
RECORD_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrow/Reserve date"),
    ("DueDate", "Due date"), ("ReturnTime", "Return date"), ("Status", "Status"),
]
ACTIVE_COLUMNS = [
    ("StudentId", "Student ID"), ("UserName", "Name"), ("BookId", "Book ID"),
    ("BookName", "Title"), ("DueDate", "Due date"), ("Status", "Status"),
]
BOOK_FIELD_LABELS = [
    ("Title", "BookName"), ("Book ID", "BookId"), ("Author", "Auth"),
    ("Category", "Category"), ("Publisher", "Publisher"), ("Publish date", "PublishTime"),
    ("Stock", "NumStorage"), ("Available", "NumCanBorrow"), ("Reserved", "NumBookinged"),
]


def _back():
    return BACK


def _current_sid():
    return auth_service.current_user["StudentId"]


def _print_book_details(book):
    for label, key in BOOK_FIELD_LABELS:
        value = book.get(key)
        print(f"  {label:<14}: {'-' if value in (None, '') else value}")


def _rows_with_role(users):
    return [dict(u, Role="Administrator" if int(u.get("IsAdmin") or 0) == 1 else "Regular user")
            for u in users]


# ----- main menu flows --------------------------------------------------
def print_banner():
    print("=" * 64)
    print("        LIBRARY MANAGEMENT SYSTEM (command-line edition)")
    print("=" * 64)


def login_flow():
    print_title("USER LOGIN")
    student_id = ask("Student ID", validator.validate_student_id)
    password = ask_password("Password")
    ok, message = auth_service.login(student_id, password)
    print_result(ok, message)
    if not ok:
        return None
    try:
        if auth_service.is_admin():
            admin_menu()
        else:
            user_menu(from_admin=False)
    finally:
        auth_service.logout()
    return None


def _collect_new_user():
    student_id = ask("Student ID (4-15 letters or digits)", validator.validate_student_id)
    if user_service.get_user_by_id(student_id):
        print_result(False, f"Student ID {student_id} is already registered.")
        return None
    name = ask("Name (1-20 characters)", validator.validate_name)
    while True:
        password = ask_password("Password (6-20 characters, no spaces)", validator.validate_password)
        repeat = ask_password("Confirm password")
        if password == repeat:
            break
        print("  The passwords do not match. Please try again.")
    tel = ask("Contact phone or email (optional)", validator.validate_contact, allow_empty=True)
    return student_id, name, password, tel


def register_flow():
    print_title("USER REGISTRATION")
    collected = _collect_new_user()
    if collected is None:
        return None
    student_id, name, password, tel = collected
    ok, message = user_service.register_user(student_id, name, password, tel)
    print_result(ok, message)
    return None


def show_system_info():
    print_title("SYSTEM INFORMATION")
    connected = db_manager.test_connection()
    summary = stats_service.get_summary()
    print(f"  Database mode      : {db_mode_manager.current_mode or 'not selected'}")
    print(f"  Database file      : {db_manager.db_path}")
    print(f"  Connection status  : {'OK' if connected else 'FAILED'}")
    print(f"  Log file           : {FILE_PATHS['log_dir']}")
    print(f"  Chart directory    : {FILE_PATHS['chart_dir']}")
    print(f"  Backup directory   : {FILE_PATHS['backup_dir']}")
    print(f"  Loan period        : {LOAN_PERIOD_DAYS} days")
    print(f"  Borrow limits      : regular users {USER_BORROW_LIMIT}, administrators {ADMIN_BORROW_LIMIT}")
    print(f"  Books / copies     : {summary['total_books']} titles, {summary['total_copies']} copies")
    print(f"  Registered users   : {summary['total_users']}")
    print(f"  Active loans       : {summary['current_loans']}")
    print(f"  Reservations       : {summary['reservations']}")
    return None


def help_menu():
    run_menu("HELP", [
        MenuItem("1", "f", "Input format instructions", show_input_help),
        MenuItem("2", "d", "Function descriptions", show_function_help),
        MenuItem("3", "k", "Shortcut key prompts", show_shortcut_help),
        MenuItem("0", "q", "Back", _back),
    ])
    return None


def show_input_help():
    print_title("INPUT FORMAT INSTRUCTIONS")
    print("  Student ID : 4-15 letters or digits, no spaces or special characters.")
    print("  Password   : 6-20 characters, no spaces (passwords are stored as MD5 hashes).")
    print("  Name       : 1-20 characters; Chinese characters, letters, spaces, . ' -")
    print("  Contact    : optional; phone number (digits, +, -, spaces) or email, max 30 characters.")
    print("  Book ID    : 1-30 letters, digits or hyphens (ISBN recommended); must be unique.")
    print("  Title      : 1-30 characters.   Author: 1-20 characters.")
    print("  Category   : optional, 1-10 characters.   Publisher: optional, 1-30 characters.")
    print("  Dates      : YYYY-MM-DD, e.g. 2024-05-31 (the date must exist).")
    print("  Stock      : whole number from 0 to 100000.")
    print("  Files      : .json or .csv; JSON may be a list of objects or {\"books\": [...]}.")
    print("  Type 'back' at any prompt to cancel the current operation.")
    return None


def show_function_help():
    print_title("FUNCTION DESCRIPTIONS")
    print("  Borrow      : borrow an available book (duplicate, limit and stock checks apply).")
    print("  Return      : return a book you borrowed; the next reservation in queue is notified.")
    print("  Reserve     : join the queue for a book that is out of stock; queue number is shown.")
    print("  Search      : find books by title (partial), author, category, book ID or publisher.")
    print("  Book status : details and circulation status (loans, reservations) of one book.")
    print("  My records  : your current loans, reservations and past returns.")
    print("  Admin       : user management, book management, circulation, statistics, data and backup.")
    print("  Statistics  : totals, low-stock books (< 3 copies), circulation ranking and PNG charts.")
    print("  Data        : backup/restore the database, import/export users and books.")
    return None


def show_shortcut_help():
    print_title("SHORTCUT KEYS")
    print("  Each menu option can be selected by its number or by the letter shown in brackets.")
    print("  0 or q  : go back to the previous menu (or log out from the top-level user menu).")
    print("  back    : type at any input prompt to cancel the current operation.")
    print("  Main menu: l login, r register, i system info, h help, x exit.")
    return None


# ----- regular user functions ----------------------------------------------
def perform_loan_action(kind, student_id):
    book_id = ask("Book ID", validator.validate_book_id)
    actions = {
        "borrow": borrow_service.borrow_book,
        "return": borrow_service.return_book,
        "reserve": borrow_service.reserve_book,
    }
    ok, message = actions[kind](student_id, book_id)
    print_result(ok, message)
    return None


def search_books_flow():
    print_title("BOOK SEARCH")
    print("  Leave a field empty to skip it. Conditions are combined.")
    title = ask("Title keyword (partial match)", validator.validate_book_name, allow_empty=True)
    author = ask("Author (exact)", validator.validate_author, allow_empty=True)
    category = ask("Category (exact)", validator.validate_category, allow_empty=True)
    book_id = ask("Book ID (exact)", validator.validate_book_id, allow_empty=True)
    publisher = ask("Publisher (exact)", validator.validate_publisher, allow_empty=True)
    if not any([title, author, category, book_id, publisher]):
        if not confirm("No condition given: list ALL books?"):
            return None
    results = search_service.search_books(title=title, author=author, category=category,
                                          book_id=book_id, publisher=publisher)
    print(f"\n  {len(results)} book(s) found.")
    print_table(results, BOOK_COLUMNS)
    return None


def book_status_flow():
    print_title("BOOK STATUS")
    book_id = ask("Book ID", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_result(False, f"Book ID {book_id} does not exist.")
        return None
    print_section("Book details")
    _print_book_details(book)
    print_section("Circulation status")
    print(f"  Copies on loan     : {int(book['NumStorage']) - int(book['NumCanBorrow'])}")
    print(f"  Copies on shelf    : {book['NumCanBorrow']}")
    print(f"  Reservations queued: {book['NumBookinged']}")
    records = [r for r in borrow_service.get_book_records(book_id)
               if int(r.get("BorrowState") or 0) == 1 or int(r.get("BookingState") or 0) > 0]
    print_table(records, [("StudentId", "Student ID"), ("UserName", "Name"),
                          ("BorrowTime", "Date"), ("DueDate", "Due date"), ("Status", "Status")])
    return None


def my_records_flow():
    print_title("MY CIRCULATION RECORDS")
    records = borrow_service.get_user_records(_current_sid())
    print_section(f"Currently borrowed ({len(records['borrowed'])})")
    print_table(records["borrowed"], RECORD_COLUMNS)
    print_section(f"Reservations ({len(records['reserved'])})")
    print_table(records["reserved"], RECORD_COLUMNS)
    print_section(f"Past records ({len(records['history'])})")
    print_table(records["history"], RECORD_COLUMNS)
    return None


def user_menu(from_admin):
    user = auth_service.current_user
    title = f"REGULAR USER FUNCTIONS - {user['Name']} ({user['StudentId']})" if from_admin \
        else f"USER MENU - {user['Name']} ({user['StudentId']})"

    def logout():
        auth_service.logout()
        return BACK

    items = [
        MenuItem("1", "b", "Borrow a book", lambda: perform_loan_action("borrow", _current_sid())),
        MenuItem("2", "r", "Return a book", lambda: perform_loan_action("return", _current_sid())),
        MenuItem("3", "v", "Reserve a book", lambda: perform_loan_action("reserve", _current_sid())),
        MenuItem("4", "s", "Search books", search_books_flow),
        MenuItem("5", "t", "Book status", book_status_flow),
        MenuItem("6", "m", "My circulation records", my_records_flow),
        MenuItem("7", "h", "Help", help_menu),
    ]
    if from_admin:
        items.append(MenuItem("0", "q", "Back to administrator menu", _back))
    else:
        items.append(MenuItem("0", "q", "Logout", logout))
    run_menu(title, items)
    return None


# ----- administrator functions ---------------------------------------------
def admin_menu():
    user = auth_service.current_user
    run_menu(f"ADMINISTRATOR MENU - {user['Name']} ({user['StudentId']})", [
        MenuItem("1", "u", "User management", user_management_menu),
        MenuItem("2", "k", "Book management", book_management_menu),
        MenuItem("3", "c", "Circulation management", circulation_menu),
        MenuItem("4", "g", "System statistics", statistics_menu),
        MenuItem("5", "d", "Data export, import and backup", data_menu),
        MenuItem("6", "f", "Regular user functions", lambda: user_menu(from_admin=True)),
        MenuItem("7", "h", "Help", help_menu),
        MenuItem("0", "q", "Logout", lambda: BACK),
    ])
    return None


def list_users_flow():
    print_title("ALL USERS")
    print_table(_rows_with_role(user_service.get_all_users()), USER_COLUMNS)
    return None


def create_user_flow():
    print_title("REGISTER NEW USER (ADMIN)")
    collected = _collect_new_user()
    if collected is None:
        return None
    student_id, name, password, tel = collected
    is_admin = confirm("Grant administrator rights to this user?")
    ok, message = user_service.create_user(student_id, name, password, tel, is_admin=is_admin)
    print_result(ok, message)
    return None


def update_user_flow():
    print_title("UPDATE USER")
    student_id = ask("Student ID of the user", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_result(False, "User not found.")
        return None
    print(f"  Name: {user['Name']}   Contact: {user['tel'] or '-'}")
    name = ask_update("New name", user["Name"], validator.validate_name)
    password = ask_optional_password("New password", validator.validate_password)
    tel = ask_update("New contact", user["tel"], validator.validate_contact)
    if name is None and password is None and tel is None:
        print("  No changes entered.")
        return None
    ok, message = user_service.update_user(student_id, name=name, password=password, tel=tel)
    print_result(ok, message)
    return None


def set_role_flow():
    print_title("SET USER PERMISSION")
    student_id = ask("Student ID of the user", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_result(False, "User not found.")
        return None
    current = "Administrator" if int(user["IsAdmin"] or 0) == 1 else "Regular user"
    print(f"  Current role: {current}")
    role = ask("New role: 1 = administrator, 0 = regular user",
               lambda v: (v in ("0", "1"), "Enter 1 or 0."))
    if not confirm(f"Change the role of {student_id} to {'Administrator' if role == '1' else 'Regular user'}?"):
        print("  Operation cancelled.")
        return None
    ok, message = user_service.set_user_role(student_id, role == "1")
    print_result(ok, message)
    return None


def delete_user_flow():
    print_title("DELETE USER")
    student_id = ask("Student ID of the user to delete", validator.validate_student_id)
    if student_id == _current_sid():
        print_result(False, "You cannot delete the account you are logged in with.")
        return None
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_result(False, "User not found.")
        return None
    if not confirm(f"Delete user {student_id} ({user['Name']}) and all their history?"):
        print("  Deletion cancelled.")
        return None
    ok, message = user_service.delete_user(student_id)
    print_result(ok, message)
    return None


def user_management_menu():
    run_menu("USER MANAGEMENT", [
        MenuItem("1", "l", "List all users", list_users_flow),
        MenuItem("2", "a", "Register a new user", create_user_flow),
        MenuItem("3", "e", "Update user information", update_user_flow),
        MenuItem("4", "p", "Set user permission (role)", set_role_flow),
        MenuItem("5", "d", "Delete user", delete_user_flow),
        MenuItem("0", "q", "Back", _back),
    ])
    return None


def add_book_flow():
    print_title("ADD BOOK")
    title = ask("Book title (1-30 characters)", validator.validate_book_name)
    book_id = ask("Book ID (unique, ISBN recommended)", validator.validate_book_id)
    if book_service.get_book_by_id(book_id):
        print_result(False, f"Book ID {book_id} already exists. Use update to change it.")
        return None
    author = ask("Author (1-20 characters)", validator.validate_author)
    category = ask("Category (optional)", validator.validate_category, allow_empty=True)
    publisher = ask("Publisher (optional)", validator.validate_publisher, allow_empty=True)
    publish_time = ask("Publication date YYYY-MM-DD (optional)", validator.validate_date, allow_empty=True)
    stock = ask("Stock quantity", validator.validate_stock)
    ok, message = book_service.add_book(title, book_id, author, category, publisher,
                                        publish_time, int(stock))
    print_result(ok, message)
    return None


def update_book_flow():
    print_title("UPDATE BOOK")
    book_id = ask("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_result(False, f"Book ID {book_id} does not exist.")
        return None
    _print_book_details(book)
    print("  Enter a new value, press Enter to keep the current value, or '-' to clear an optional field.")
    values = {
        "book_name": ask_update("Title", book["BookName"], validator.validate_book_name),
        "auth": ask_update("Author", book["Auth"], validator.validate_author),
        "category": ask_update("Category", book["Category"], validator.validate_category),
        "publisher": ask_update("Publisher", book["Publisher"], validator.validate_publisher),
        "publish_time": ask_update("Publication date", book["PublishTime"],
                                   lambda v: validator.validate_date(v)),
        "num_storage": ask_update("Stock quantity", book["NumStorage"], validator.validate_stock),
    }
    changes = {k: v for k, v in values.items() if v is not None}
    if not changes:
        print("  No changes entered.")
        return None
    ok, message = book_service.update_book(book_id, **changes)
    print_result(ok, message)
    return None


def delete_book_flow():
    print_title("DELETE BOOK")
    book_id = ask("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_result(False, f"Book ID {book_id} does not exist.")
        return None
    _print_book_details(book)
    if not confirm(f"Delete book '{book['BookName']}' ({book_id})?"):
        print("  Deletion cancelled.")
        return None
    ok, message = book_service.delete_book(book_id)
    print_result(ok, message)
    return None


def list_books_flow():
    print_title("ALL BOOKS")
    books = search_service.search_books()
    print(f"  {len(books)} book(s) in the catalogue.")
    print_table(books, BOOK_COLUMNS)
    return None


def import_books_flow():
    print_title("IMPORT BOOKS (JSON / CSV)")
    path = ask("Path to the .json or .csv file")
    ok, message = data_io_service.import_books(path)
    print_result(ok, message)
    return None


def export_books_flow():
    print_title("EXPORT BOOKS (JSON)")
    path = ask("Output file path (Enter for default location)", allow_empty=True)
    ok, message = data_io_service.export_books_json(path)
    print_result(ok, message)
    return None


def book_management_menu():
    run_menu("BOOK MANAGEMENT", [
        MenuItem("1", "a", "Add a book", add_book_flow),
        MenuItem("2", "e", "Update book information", update_book_flow),
        MenuItem("3", "d", "Delete a book", delete_book_flow),
        MenuItem("4", "s", "Search books", search_books_flow),
        MenuItem("5", "t", "Book status", book_status_flow),
        MenuItem("6", "l", "List all books", list_books_flow),
        MenuItem("7", "i", "Import books (JSON/CSV)", import_books_flow),
        MenuItem("8", "x", "Export books (JSON)", export_books_flow),
        MenuItem("0", "q", "Back", _back),
    ])
    return None


def circulation_action_flow(kind):
    student_id = ask("Student ID", validator.validate_student_id)
    return perform_loan_action(kind, student_id)


def active_records_flow():
    print_title("ACTIVE LOANS AND RESERVATIONS")
    records = borrow_service.get_active_records()
    print(f"  {len(records)} active record(s).")
    print_table(records, ACTIVE_COLUMNS)
    return None


def circulation_menu():
    run_menu("CIRCULATION MANAGEMENT", [
        MenuItem("1", "b", "Borrow a book for a user", lambda: circulation_action_flow("borrow")),
        MenuItem("2", "r", "Return a book for a user", lambda: circulation_action_flow("return")),
        MenuItem("3", "v", "Reserve a book for a user", lambda: circulation_action_flow("reserve")),
        MenuItem("4", "l", "View all active loans and reservations", active_records_flow),
        MenuItem("0", "q", "Back", _back),
    ])
    return None


def summary_flow():
    print_title("SYSTEM STATISTICS")
    summary = stats_service.get_summary()
    print(f"  Total book titles      : {summary['total_books']}")
    print(f"  Total copies           : {summary['total_copies']}")
    print(f"  Total users            : {summary['total_users']}")
    print(f"  Current loans          : {summary['current_loans']}")
    print(f"  Current reservations   : {summary['reservations']}")
    return None


def low_stock_flow():
    print_title("BOOKS WITH INSUFFICIENT STOCK (fewer than 3 copies)")
    print_table(stats_service.get_low_stock_books(),
                [("BookName", "Title"), ("BookId", "Book ID"), ("NumStorage", "Current stock")])
    return None


def frequency_flow():
    print_title("CIRCULATION FREQUENCY (most frequent first)")
    print_table(stats_service.get_circulation_frequency(),
                [("BookName", "Title"), ("BookId", "Book ID"), ("Frequency", "Circulations")])
    return None


def charts_flow():
    print_title("GENERATE STATISTICAL CHARTS")
    chart_generator.cleanup_old_charts()
    results = []
    stock_rows = stats_service.get_stock_rows()
    results.append(("Stock bar chart", chart_generator.stock_bar_chart(stock_rows)))
    freq_rows = stats_service.get_circulation_frequency()[:15]
    results.append(("Circulation bar chart", chart_generator.circulation_bar_chart(freq_rows)))
    on_loan, available = stats_service.get_loan_status()
    results.append(("Loan status pie chart", chart_generator.loan_status_pie_chart(on_loan, available)))
    for label, path in results:
        if path:
            print(f"  {label}: saved to {path}")
        else:
            print(f"  {label}: not generated (no data or chart error)")
    return None


def statistics_menu():
    run_menu("SYSTEM STATISTICS", [
        MenuItem("1", "s", "Overall summary", summary_flow),
        MenuItem("2", "w", "Books with insufficient stock", low_stock_flow),
        MenuItem("3", "f", "Circulation frequency ranking", frequency_flow),
        MenuItem("4", "c", "Generate charts (PNG)", charts_flow),
        MenuItem("0", "q", "Back", _back),
    ])
    return None


def backup_flow():
    print_title("BACKUP DATABASE")
    path = backup_service.backup_database()
    if path:
        print_result(True, f"Database backed up to {path}")
    else:
        print_result(False, "Backup failed. Check the system log for details.")
    return None


def restore_flow():
    print_title("RESTORE DATABASE FROM BACKUP")
    backups = backup_service.list_backups()
    if not backups:
        print_result(False, "No backup files were found in the backup directory.")
        return None
    for index, path in enumerate(backups, start=1):
        print(f"  {index:>2}. {path}")
    choice = ask("Backup number to restore", lambda v: (v.isdigit() and 1 <= int(v) <= len(backups),
                                                       f"Enter a number between 1 and {len(backups)}."))
    selected = backups[int(choice) - 1]
    if not confirm("Restoring replaces ALL current data (a safety backup is made first)."):
        print("  Restore cancelled.")
        return None
    ok, message = backup_service.restore_backup(selected)
    print_result(ok, message)
    return None


def export_users_flow():
    print_title("EXPORT USERS (CSV)")
    path = ask("Output file path (Enter for default location)", allow_empty=True)
    ok, message = data_io_service.export_users_csv(path)
    print_result(ok, message)
    return None


def import_users_flow():
    print_title("IMPORT USERS (JSON / CSV)")
    path = ask("Path to the .json or .csv file")
    ok, message = data_io_service.import_users(path)
    print_result(ok, message)
    return None


def data_menu():
    run_menu("DATA EXPORT, IMPORT AND BACKUP", [
        MenuItem("1", "b", "Backup database now", backup_flow),
        MenuItem("2", "r", "Restore database from backup", restore_flow),
        MenuItem("3", "u", "Export users (CSV)", export_users_flow),
        MenuItem("4", "m", "Import users (JSON/CSV)", import_users_flow),
        MenuItem("5", "i", "Import books (JSON/CSV)", import_books_flow),
        MenuItem("6", "x", "Export books (JSON)", export_books_flow),
        MenuItem("0", "q", "Back", _back),
    ])
    return None


# ----- application entry ---------------------------------------------------
def run_app():
    print_banner()
    try:
        db_mode_manager.select_database_mode(prefer_sqlite=True)
    except Exception as exc:
        log_error("startup", str(exc))
        print(f"Database mode selection failed: {exc}")
    init_database()
    backup_service.start_periodic_backup()
    log_system_event("STARTUP", "library management system started")
    try:
        run_menu("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", [
            MenuItem("1", "l", "User login", login_flow),
            MenuItem("2", "r", "User registration", register_flow),
            MenuItem("3", "i", "System information", show_system_info),
            MenuItem("4", "h", "Help information", help_menu),
            MenuItem("0", "x", "Exit system", _exit_system),
        ])
    except ExitProgram:
        pass
    finally:
        backup_service.stop_periodic_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "library management system stopped")
        print("\nThank you for using the Library Management System. Goodbye!")
    return 0


def _exit_system():
    raise ExitProgram()
