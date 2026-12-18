"""Multi-level command-line menus for administrators and regular users."""

import getpass

from cli.console import (
    CANCEL_TOKEN,
    CancelInput,
    ExitProgram,
    GoToMain,
    confirm,
    menu_choice,
    print_header,
    print_table,
    prompt,
    show_help,
)
from config.database_mode import db_mode_manager
from config.settings import (
    ADMIN_BORROW_LIMIT,
    FILE_PATHS,
    LOAN_PERIOD_DAYS,
    LOW_STOCK_THRESHOLD,
    REGULAR_BORROW_LIMIT,
    WARNING_STOCK_THRESHOLD,
)
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_service import data_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import TABLE_NAMES, DatabaseError, db_manager
from utils.logger import log_error
from utils.validators import validator
import os

MAIN_OPTIONS = [
    ("1", "Login"),
    ("2", "Register new account"),
    ("3", "System information"),
    ("4", "Help"),
    ("0", "Exit system"),
]

USER_OPTIONS = [
    ("1", "Borrow a book"),
    ("2", "Return a book"),
    ("3", "Reserve an out-of-stock book"),
    ("4", "Query books and my records"),
    ("0", "Back"),
]

ADMIN_OPTIONS = [
    ("1", "User management"),
    ("2", "Book management"),
    ("3", "Circulation management"),
    ("4", "System statistics and charts"),
    ("5", "Data import/export and backup"),
    ("6", "Regular user functions (borrow, return, reserve, query)"),
    ("0", "Logout"),
]

QUERY_OPTIONS = [
    ("1", "Search books"),
    ("2", "Book status and circulation"),
    ("3", "My circulation history"),
    ("0", "Back"),
]

BOOK_MENU_OPTIONS = [
    ("1", "Add book"),
    ("2", "Update book"),
    ("3", "Delete book"),
    ("4", "Search books"),
    ("5", "Book status"),
    ("0", "Back"),
]

USER_MENU_OPTIONS = [
    ("1", "List all users"),
    ("2", "Register new user"),
    ("3", "View user"),
    ("4", "Update user"),
    ("5", "Delete user"),
    ("6", "Change user permission (administrator flag)"),
    ("0", "Back"),
]

CIRCULATION_OPTIONS = [
    ("1", "Borrow a book for a student"),
    ("2", "Return a book for a student"),
    ("3", "Reserve a book for a student"),
    ("4", "List all active loans"),
    ("5", "View a student's circulation history"),
    ("0", "Back"),
]

DATA_OPTIONS = [
    ("1", "Export users to CSV"),
    ("2", "Export books to JSON"),
    ("3", "Import users (JSON or CSV)"),
    ("4", "Import books (JSON or CSV)"),
    ("5", "Back up database now"),
    ("6", "Restore database from a backup"),
    ("7", "List backup files"),
    ("0", "Back"),
]

SEARCH_OPTIONS = [
    ("1", "Title (fuzzy match)"),
    ("2", "Author (exact)"),
    ("3", "Category (exact)"),
    ("4", "Book ID (exact)"),
    ("5", "Publisher (exact)"),
    ("0", "Back"),
]
SEARCH_CRITERIA = {"1": "title", "2": "author", "3": "category", "4": "book_id", "5": "publisher"}

BOOK_COLUMNS = [
    ("BookRowId", "Rec#"),
    ("BookName", "Title"),
    ("BookId", "Book ID"),
    ("Auth", "Author"),
    ("Category", "Category"),
    ("Publisher", "Publisher"),
    ("PublishTime", "Pub. date"),
    ("NumStorage", "Stock"),
    ("NumCanBorrow", "Available"),
    ("NumBookinged", "Reserved"),
]

USER_COLUMNS = [
    ("StudentId", "Student ID"),
    ("Name", "Name"),
    ("Role", "Role"),
    ("tel", "Contact"),
    ("CreateTime", "Created"),
]

HISTORY_COLUMNS = [
    ("BookId", "Book ID"),
    ("BookName", "Title"),
    ("BorrowTime", "Date"),
    ("DueDate", "Due"),
    ("ReturnTime", "Returned"),
    ("Status", "Status"),
]


# ----- generic helpers -----

def _require_admin():
    if not auth_service.is_admin():
        print("Access denied: administrator privileges are required.")
        return False
    return True


def ask_valid(label, validate, optional=False, secret=False):
    """Prompt until the input passes validate(). Returns None for an empty optional field."""
    hint = " (Enter to skip)" if optional else ""
    while True:
        value = getpass.getpass(f"{label}{hint}: ") if secret else prompt(f"{label}{hint}: ")
        if value.lower() == CANCEL_TOKEN:
            raise CancelInput()
        if value == "" and optional:
            return None
        ok, error = validate(value)
        if ok:
            return value
        print(f"  Error: {error}")


def show_result(result):
    ok, message = result
    print(("SUCCESS: " if ok else "ERROR: ") + message)


def run_action(action, *args):
    """Run a menu action, converting unexpected failures into friendly messages."""
    try:
        action(*args)
    except CancelInput:
        print("Operation cancelled.")
    except (ExitProgram, GoToMain):
        raise
    except DatabaseError as exc:
        print(f"Error: {exc}")
    except Exception as exc:  # keep the program running on unexpected errors
        log_error(getattr(action, "__name__", "action"), f"{type(exc).__name__}: {exc}")
        print("An unexpected error occurred. The operation was cancelled; see logs/system.log.")


def _due_text(date_text):
    import datetime

    due = datetime.date.fromisoformat(date_text) + datetime.timedelta(days=LOAN_PERIOD_DAYS)
    return due.isoformat()


# ----- main menu and session handling -----

def run_main_menu():
    while True:
        try:
            choice = menu_choice("MAIN MENU - Library Management System", MAIN_OPTIONS)
        except GoToMain:
            continue
        try:
            if choice == "1":
                run_action(handle_login)
            elif choice == "2":
                run_action(handle_register)
            elif choice == "3":
                run_action(show_system_info)
            elif choice == "4":
                show_help()
            elif choice == "0":
                return
        except GoToMain:
            continue


def handle_login():
    student_id = prompt("Student ID: ")
    password = getpass.getpass("Password: ")
    ok, message = auth_service.login(student_id, password)
    print(message)
    if not ok:
        return
    try:
        if auth_service.is_admin():
            run_admin_menu()
        else:
            run_user_menu()
    finally:
        auth_service.logout()
        print("You have been logged out.")


def handle_register():
    print_header("REGISTER NEW ACCOUNT (type !cancel to abort)")
    student_id = ask_valid("Student ID (1-20 letters/digits)", validator.validate_student_id)
    name = ask_valid("Name (1-20 characters)", validator.validate_name)
    password = ask_valid("Password (6-40 characters)", validator.validate_password, secret=True)
    tel = ask_valid("Contact (phone or email)", validator.validate_contact, optional=True)
    show_result(user_service.register_user(student_id, name, password, tel))


# ----- regular user menus -----

def run_user_menu():
    while True:
        current = auth_service.current_user
        if current is None:
            return
        sid = current["StudentId"]
        choice = menu_choice(f"USER MENU - {current['Name']} ({sid})", USER_OPTIONS)
        if choice == "1":
            run_action(do_borrow, sid)
        elif choice == "2":
            run_action(do_return, sid)
        elif choice == "3":
            run_action(do_reserve, sid)
        elif choice == "4":
            run_action(run_query_menu, sid)
        elif choice == "0":
            return


def do_borrow(student_id):
    book_id = ask_valid("Book ID", validator.validate_book_id)
    show_result(borrow_service.borrow_book(student_id, book_id))


def do_return(student_id):
    book_id = ask_valid("Book ID to return", validator.validate_book_id)
    show_result(borrow_service.return_book(student_id, book_id))


def do_reserve(student_id):
    book_id = ask_valid("Book ID to reserve", validator.validate_book_id)
    show_result(borrow_service.reserve_book(student_id, book_id))


def run_query_menu(student_id):
    while True:
        choice = menu_choice("QUERY MENU", QUERY_OPTIONS)
        if choice == "1":
            run_action(do_search_books)
        elif choice == "2":
            run_action(do_book_status)
        elif choice == "3":
            run_action(do_history, student_id)
        elif choice == "0":
            return


def do_search_books():
    choice = menu_choice("SEARCH BOOKS", SEARCH_OPTIONS)
    if choice == "0":
        return
    keyword = prompt("Keyword: ")
    if not keyword:
        print("Keyword cannot be empty.")
        return
    results = book_service.search_books(SEARCH_CRITERIA[choice], keyword)
    print(f"Found {len(results)} book record(s).")
    print_table(results, BOOK_COLUMNS)


def do_book_status():
    book_id = ask_valid("Book ID", validator.validate_book_id)
    status = book_service.get_book_status(book_id)
    if status is None:
        print(f"Book '{book_id}' was not found.")
        return
    print_header(f"BOOK STATUS - {book_id}")
    print_table(status["rows"], BOOK_COLUMNS)
    print("\nActive loans:")
    print_table(status["loans"], [("StudentId", "Student ID"), ("BorrowTime", "Borrowed"), ("DueDate", "Due")])
    print("\nReservation queue:")
    print_table(status["queue"], [("QueueNumber", "Queue #"), ("StudentId", "Student ID"), ("ReservedOn", "Reserved on")])
    print("\nReady for pickup:")
    print_table(status["ready"], [("StudentId", "Student ID"), ("ReservedOn", "Reserved on")])


def do_history(student_id):
    history = borrow_service.get_user_history(student_id)
    print_header("CURRENTLY BORROWED")
    print_table(history["borrowing"], HISTORY_COLUMNS)
    print_header("RETURNED HISTORY")
    print_table(history["returned"], HISTORY_COLUMNS)
    print_header("RESERVATIONS")
    print_table(history["reserved"], HISTORY_COLUMNS)


# ----- administrator menus -----

def run_admin_menu():
    while True:
        if not auth_service.is_admin():
            return
        current = auth_service.current_user
        choice = menu_choice(f"ADMINISTRATOR MENU - {current['Name']} ({current['StudentId']})", ADMIN_OPTIONS)
        if choice == "1":
            run_action(run_user_management)
        elif choice == "2":
            run_action(run_book_management)
        elif choice == "3":
            run_action(run_circulation_management)
        elif choice == "4":
            run_action(show_statistics)
        elif choice == "5":
            run_action(run_data_menu)
        elif choice == "6":
            run_action(run_user_menu)
        elif choice == "0":
            return


def run_user_management():
    if not _require_admin():
        return
    while True:
        choice = menu_choice("USER MANAGEMENT", USER_MENU_OPTIONS)
        if choice == "1":
            run_action(do_list_users)
        elif choice == "2":
            run_action(handle_register)
        elif choice == "3":
            run_action(do_view_user)
        elif choice == "4":
            run_action(do_update_user)
        elif choice == "5":
            run_action(do_delete_user)
        elif choice == "6":
            run_action(do_change_permission)
        elif choice == "0":
            return


def do_list_users():
    users = user_service.get_all_users()
    for user in users:
        user["Role"] = "Administrator" if int(user.get("IsAdmin") or 0) == 1 else "Regular user"
    print(f"Total users: {len(users)}")
    print_table(users, USER_COLUMNS)


def do_view_user():
    sid = ask_valid("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        return
    user["Role"] = "Administrator" if int(user.get("IsAdmin") or 0) == 1 else "Regular user"
    print_table([user], USER_COLUMNS)


def do_update_user():
    sid = ask_valid("Student ID to update", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        return
    print("Leave a field empty to keep its current value.")
    name = ask_valid(f"Name [{user['Name']}]", validator.validate_name, optional=True)
    password = ask_valid("New password", validator.validate_password, optional=True, secret=True)
    tel = ask_valid(f"Contact [{user['tel'] or ''}]", validator.validate_contact, optional=True)
    show_result(user_service.update_user(sid, name, password, tel))


def do_delete_user():
    sid = ask_valid("Student ID to delete", validator.validate_student_id)
    if not confirm(f"Permanently delete user '{sid}' and their circulation history?"):
        print("Deletion cancelled.")
        return
    show_result(user_service.delete_user(sid))


def do_change_permission():
    sid = ask_valid("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        return
    print(f"Current role: {'Administrator' if int(user['IsAdmin'] or 0) == 1 else 'Regular user'}")
    flag = ask_valid("New role (1 = administrator, 0 = regular user)", validator.validate_role)
    if not confirm(f"Change the role of '{sid}'?"):
        print("Change cancelled.")
        return
    show_result(user_service.set_admin_flag(sid, flag == "1"))


def run_book_management():
    if not _require_admin():
        return
    while True:
        choice = menu_choice("BOOK MANAGEMENT", BOOK_MENU_OPTIONS)
        if choice == "1":
            run_action(do_add_book)
        elif choice == "2":
            run_action(do_update_book)
        elif choice == "3":
            run_action(do_delete_book)
        elif choice == "4":
            run_action(do_search_books)
        elif choice == "5":
            run_action(do_book_status)
        elif choice == "0":
            return


def do_add_book():
    print_header("ADD BOOK (type !cancel to abort)")
    title = ask_valid("Book title (1-30 characters)", validator.validate_book_name)
    book_id = ask_valid("Book ID (ISBN recommended)", validator.validate_book_id)
    author = ask_valid("Author (1-20 characters)", validator.validate_author)
    category = ask_valid("Category", validator.validate_category, optional=True)
    publisher = ask_valid("Publisher", validator.validate_publisher, optional=True)
    publish_time = ask_valid("Publication date YYYY-MM-DD", validator.validate_date, optional=True)
    stock = ask_valid("Stock quantity (non-negative integer)", validator.validate_stock)
    show_result(book_service.add_book(title, book_id, author, category, publisher, publish_time, int(stock)))


def do_update_book():
    book_id = ask_valid("Book ID to update", validator.validate_book_id)
    rows = book_service.get_books_by_id(book_id)
    if not rows:
        print(f"Book '{book_id}' was not found.")
        return
    print_table(rows, BOOK_COLUMNS)
    if len(rows) > 1:
        row_id = int(ask_valid("Record number (Rec#) to update", validator.validate_integer))
    else:
        row_id = rows[0]["BookRowId"]
    row = next((r for r in rows if r["BookRowId"] == row_id), None)
    if row is None:
        print("That record number does not belong to this book ID.")
        return
    print("Leave a field empty to keep its current value.")
    fields = [
        ("book_name", "Title", "BookName", validator.validate_book_name),
        ("book_id", "Book ID", "BookId", validator.validate_book_id),
        ("auth", "Author", "Auth", validator.validate_author),
        ("category", "Category", "Category", validator.validate_category),
        ("publisher", "Publisher", "Publisher", validator.validate_publisher),
        ("publish_time", "Publication date", "PublishTime", validator.validate_date),
        ("num_storage", "Stock quantity", "NumStorage", validator.validate_stock),
    ]
    updates = {}
    for key, label, column, checker in fields:
        current = "" if row.get(column) is None else str(row.get(column))
        value = ask_valid(f"{label} [{current}]", checker, optional=True)
        if value is not None and value != current:
            updates[key] = value
    if not updates:
        print("No changes were entered.")
        return
    show_result(book_service.update_book(row_id, updates))


def do_delete_book():
    book_id = ask_valid("Book ID to delete", validator.validate_book_id)
    if not confirm(f"Permanently delete all records of book '{book_id}'?"):
        print("Deletion cancelled.")
        return
    show_result(book_service.delete_book(book_id))


def run_circulation_management():
    if not _require_admin():
        return
    while True:
        choice = menu_choice("CIRCULATION MANAGEMENT", CIRCULATION_OPTIONS)
        if choice == "1":
            run_action(_admin_borrow)
        elif choice == "2":
            run_action(_admin_return)
        elif choice == "3":
            run_action(_admin_reserve)
        elif choice == "4":
            run_action(_list_loans)
        elif choice == "5":
            run_action(_admin_history)
        elif choice == "0":
            return


def _admin_borrow():
    sid = ask_valid("Student ID", validator.validate_student_id)
    do_borrow(sid)


def _admin_return():
    sid = ask_valid("Student ID", validator.validate_student_id)
    do_return(sid)


def _admin_reserve():
    sid = ask_valid("Student ID", validator.validate_student_id)
    do_reserve(sid)


def _list_loans():
    loans = borrow_service.list_active_loans()
    print(f"Active loans: {len(loans)}")
    print_table(loans, [("StudentId", "Student ID"), ("BookId", "Book ID"),
                        ("BookName", "Title"), ("BorrowTime", "Borrowed")])


def _admin_history():
    sid = ask_valid("Student ID", validator.validate_student_id)
    do_history(sid)


def show_statistics():
    if not _require_admin():
        return
    overview = stats_service.overview()
    print_header("SYSTEM STATISTICS")
    rows = [
        ("Total book records", "total_books"),
        ("Total copies in stock", "total_copies"),
        ("Copies available to borrow", "available_copies"),
        ("Total users", "total_users"),
        ("Current loans", "active_loans"),
        ("Waiting reservations", "waiting_reservations"),
        ("Ready reservations", "ready_reservations"),
    ]
    for label, key in rows:
        print(f"  {label:<28}: {overview[key]}")

    print_header(f"LOW STOCK BOOKS (stock < {LOW_STOCK_THRESHOLD})")
    low = stats_service.low_stock_books(LOW_STOCK_THRESHOLD)
    for item in low:
        item["Level"] = "WARNING" if item["NumStorage"] < WARNING_STOCK_THRESHOLD else "LOW"
    print_table(low, [("BookName", "Title"), ("BookId", "Book ID"), ("NumStorage", "Stock"), ("Level", "Level")])

    print_header("CIRCULATION FREQUENCY")
    frequency = stats_service.circulation_frequency()
    print_table(frequency, [("BookName", "Title"), ("BookId", "Book ID"), ("Times", "Times")])

    if confirm("Generate statistical charts (PNG) in the data/charts directory?"):
        paths = stats_service.generate_charts()
        if paths:
            for path in paths:
                print(f"Chart saved: {path}")
        else:
            print("No charts were generated (no data or matplotlib unavailable).")


def run_data_menu():
    if not _require_admin():
        return
    while True:
        choice = menu_choice("DATA IMPORT/EXPORT AND BACKUP", DATA_OPTIONS)
        if choice == "1":
            run_action(_export_users)
        elif choice == "2":
            run_action(_export_books)
        elif choice == "3":
            run_action(_import_users)
        elif choice == "4":
            run_action(_import_books)
        elif choice == "5":
            run_action(_backup_now)
        elif choice == "6":
            run_action(_restore_backup)
        elif choice == "7":
            run_action(_list_backups)
        elif choice == "0":
            return


def _output_path(default_name):
    path = prompt(f"Output file path [{os.path.join(FILE_PATHS['data_dir'], default_name)}]: ")
    return path or os.path.join(FILE_PATHS["data_dir"], default_name)


def _input_path(label):
    path = prompt(f"{label}: ")
    if not path:
        raise CancelInput()
    return path


def _export_users():
    show_result(data_service.export_users_csv(_output_path("users_export.csv")))


def _export_books():
    show_result(data_service.export_books_json(_output_path("books_export.json")))


def _import_users():
    show_result(data_service.import_users(_input_path("Path to user file (.json or .csv)")))


def _import_books():
    show_result(data_service.import_books(_input_path("Path to book file (.json or .csv)")))


def _backup_now():
    show_result(data_service.backup_database())


def _list_backups():
    backups = data_service.list_backups()
    if not backups:
        print("No backup files found in data/backup.")
    for path in backups:
        print(f"  {path}")


def _restore_backup():
    _list_backups()
    path = _input_path("Backup file path to restore")
    if not confirm("This overwrites the current database (a safety backup is made first). Continue?"):
        print("Restore cancelled.")
        return
    show_result(data_service.restore_database(path))


def show_system_info():
    print_header("SYSTEM INFORMATION")
    print(f"Database mode : {db_mode_manager.current_mode}")
    print(f"Database file : {db_manager.db_path}")
    print(f"Connection    : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"Log directory : {FILE_PATHS['log_dir']}")
    print(f"Charts dir    : {FILE_PATHS['charts_dir']}")
    print(f"Backup dir    : {FILE_PATHS['backup_dir']}")
    print(f"Borrow limits : regular {REGULAR_BORROW_LIMIT}, administrator {ADMIN_BORROW_LIMIT}")
    print(f"Loan period   : {LOAN_PERIOD_DAYS} days")
    for table in TABLE_NAMES:
        try:
            count = db_manager.execute_query(f"SELECT COUNT(*) AS c FROM {table}")[0]["c"]
            print(f"Table {table:<10}: {count} record(s)")
        except DatabaseError as exc:
            print(f"Table {table:<10}: not accessible ({exc})")
