"""Command-line menus: main menu, user menu and administrator menus."""
from config.settings import APP_NAME, APP_VERSION, FILE_PATHS, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.import_export_service import import_export_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.validators import validator
from cli.console import (
    MenuItem,
    ask,
    confirm,
    print_header,
    print_result,
    print_table,
    read_input,
    read_password,
    run_menu,
    show_help,
)

USER_COLUMNS = [("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
                ("Tel", "Contact"), ("CreateTime", "Created")]
BOOK_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"),
                ("Category", "Category"), ("Publisher", "Publisher"), ("PublishTime", "Published"),
                ("NumStorage", "Stock"), ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved")]


def _current_id() -> str:
    return auth_service.current_user.student_id


def _print_books(books) -> None:
    print_table([book.to_dict() for book in books], BOOK_COLUMNS)


# ---------------------------------------------------------------- startup

def print_startup_report() -> None:
    """Report database connection status and table structures."""
    print_header(f"{APP_NAME} v{APP_VERSION}")
    connected = db_manager.test_connection()
    print("Database mode : SQLite")
    print(f"Database file : {db_manager.db_path}")
    print(f"Connection    : {'OK' if connected else 'FAILED'}")
    if not connected:
        print("Warning: the database is unavailable. Check the file location and permissions.")
        return
    for table in ("user", "book", "user_book"):
        try:
            columns = db_manager.execute_query(f"PRAGMA table_info({table})")
        except DatabaseError:
            print(f"  Table '{table}': unavailable")
            continue
        print(f"  Table '{table}':")
        for column in columns:
            pk = " PRIMARY KEY" if column["pk"] else ""
            print(f"     - {column['name']} {column['type']}{pk}")
    print("Default administrator student ID: admin (change the default password after first login).")


# ---------------------------------------------------------------- main & account

def main_menu() -> None:
    items = [
        MenuItem("1", "User login", login_flow, "l"),
        MenuItem("2", "Register new account", register_flow, "r"),
        MenuItem("3", "System information", system_info, "i"),
        MenuItem("4", "Help center", help_center),
    ]
    run_menu("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", items, top_level=True, help_topic="all")


def help_center() -> None:
    items = [
        MenuItem("1", "Input format instructions", lambda: show_help("input"), "f"),
        MenuItem("2", "Function descriptions", lambda: show_help("functions"), "d"),
        MenuItem("3", "Shortcut keys", lambda: show_help("shortcuts"), "k"),
        MenuItem("4", "Borrowing rules", lambda: show_help("borrowing"), "w"),
    ]
    run_menu("HELP CENTER", items, help_topic="all")


def system_info() -> None:
    print_header("SYSTEM INFORMATION")
    print(f"  Application : {APP_NAME} v{APP_VERSION}")
    print(f"  Database    : SQLite ({FILE_PATHS['db_file']})")
    print(f"  Log file    : {FILE_PATHS['log_file']}")
    print(f"  Charts      : {FILE_PATHS['charts_dir']}")
    print(f"  Backups     : {FILE_PATHS['backup_dir']}")
    summary = stats_service.get_summary()
    if summary:
        print(f"  Titles      : {summary['total_books']}   Copies: {summary['total_copies']}")
        print(f"  Users       : {summary['total_users']}")
        print(f"  Active loans: {summary['active_loans']}   Reservations: {summary['reservations']}")


def _account_form():
    """Collect registration fields. Returns (student_id, name, password, tel) or None on mismatch."""
    student_id = ask("Student ID (1-20 letters/digits, ! to cancel): ", validator.validate_student_id)
    name = ask("Name (1-20 chars, Chinese/English): ", validator.validate_name)
    password = read_password("Password (6-32 characters): ")
    ok, message = validator.validate_password(password)
    if not ok:
        print_result(False, message)
        return None
    confirm_pwd = read_password("Confirm password: ")
    if password != confirm_pwd:
        print_result(False, "The passwords do not match.")
        return None
    tel = ask("Contact phone or e-mail (optional, Enter to skip): ", validator.validate_tel, optional=True)
    return student_id, name, password, tel


def register_flow() -> None:
    print_header("USER REGISTRATION")
    form = _account_form()
    if form is None:
        return
    ok, message = user_service.register_user(*form)
    print_result(ok, message)


def login_flow() -> None:
    print_header("USER LOGIN")
    student_id = ask("Student ID (! to cancel): ", validator.validate_student_id)
    password = read_password("Password: ")
    ok, message = auth_service.login(student_id, password)
    print_result(ok, message)
    if not ok:
        return
    try:
        if auth_service.current_user.is_admin:
            admin_menu()
        else:
            user_menu()
    finally:
        auth_service.logout()


# ---------------------------------------------------------------- regular user

def user_menu() -> None:
    items = [
        MenuItem("1", "Borrow a book", borrow_action, "b"),
        MenuItem("2", "Return a book", return_action, "r"),
        MenuItem("3", "Reserve an out-of-stock book", reserve_action, "v"),
        MenuItem("4", "Cancel a reservation", cancel_reservation_action, "c"),
        MenuItem("5", "My circulation history", my_records_action, "m"),
        MenuItem("6", "Search books", search_books_action, "s"),
        MenuItem("7", "Book status query", book_status_action, "t"),
        MenuItem("8", "Change my password", change_password_action, "p"),
    ]
    run_menu(f"USER MENU - {_current_id()}", items, help_topic="borrowing")


def borrow_action() -> None:
    print_header("BORROW BOOK")
    book_id = ask("Book ID (! to cancel): ", validator.validate_book_id)
    ok, message = borrow_service.borrow_book(_current_id(), book_id)
    print_result(ok, message)


def return_action() -> None:
    print_header("RETURN BOOK")
    book_id = ask("Book ID (! to cancel): ", validator.validate_book_id)
    ok, message = borrow_service.return_book(_current_id(), book_id)
    print_result(ok, message)


def reserve_action() -> None:
    print_header("RESERVE BOOK")
    book_id = ask("Book ID (! to cancel): ", validator.validate_book_id)
    ok, message = borrow_service.reserve_book(_current_id(), book_id)
    print_result(ok, message)


def cancel_reservation_action() -> None:
    print_header("CANCEL RESERVATION")
    book_id = ask("Book ID (! to cancel): ", validator.validate_book_id)
    ok, message = borrow_service.cancel_reservation(_current_id(), book_id)
    print_result(ok, message)


def my_records_action() -> None:
    print_header("MY CIRCULATION HISTORY")
    records = borrow_service.get_user_records(_current_id())
    if records is None:
        print_result(False, "Records could not be loaded. Please try again later.")
        return
    print("\n  [Currently borrowed]")
    print_table(records["borrowed"], [("BookId", "Book ID"), ("BookName", "Title"),
                                      ("BorrowTime", "Borrowed"), ("DueDate", "Due"),
                                      ("Overdue", "Overdue")])
    print("\n  [Past borrowings]")
    print_table(records["history"], [("BookId", "Book ID"), ("BookName", "Title"),
                                     ("BorrowTime", "Borrowed"), ("ReturnTime", "Returned")])
    print("\n  [Reservations]")
    print_table(records["reservations"], [("BookId", "Book ID"), ("BookName", "Title"),
                                          ("QueueNumber", "Queue No.")])


def search_books_action() -> None:
    print_header("SEARCH BOOKS")
    print("  Enter at least one condition; leave others empty. Conditions are combined.")
    title = read_input("Title keyword (partial match): ")
    author = read_input("Author (exact): ")
    category = read_input("Category (exact): ")
    publisher = read_input("Publisher (exact): ")
    book_id = read_input("Book ID (exact): ")
    if not any([title, author, category, publisher, book_id]):
        print_result(False, "Please provide at least one search condition.")
        return
    books = book_service.search_books(title or None, author or None, category or None,
                                      publisher or None, book_id or None)
    _print_books(books)


def book_status_action() -> None:
    print_header("BOOK STATUS")
    book_id = ask("Book ID (! to cancel): ", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_result(False, "Book not found.")
        return
    _print_books([book])
    print(f"  Borrowed copies : {book.num_borrowed}")
    print(f"  Reservations    : {book.num_booking}")
    circulation = borrow_service.get_book_circulation(book_id)
    print_table(circulation, [("StudentId", "Student ID"), ("BorrowTime", "Borrowed"),
                              ("ReturnTime", "Returned"), ("BorrowState", "On loan"),
                              ("BookingState", "Queue No.")])


def change_password_action() -> None:
    print_header("CHANGE PASSWORD")
    new_password = read_password("New password (6-32 characters): ")
    ok, message = validator.validate_password(new_password)
    if not ok:
        print_result(False, message)
        return
    if read_password("Confirm new password: ") != new_password:
        print_result(False, "The passwords do not match.")
        return
    ok, message = user_service.update_user(_current_id(), password=new_password)
    print_result(ok, message)


# ---------------------------------------------------------------- administrator

def admin_menu() -> None:
    items = [
        MenuItem("1", "User management", user_management_menu, "u"),
        MenuItem("2", "Book management", book_management_menu, "k"),
        MenuItem("3", "Circulation management", circulation_menu, "c"),
        MenuItem("4", "System statistics", statistics_menu, "s"),
        MenuItem("5", "Data import / export", data_menu, "d"),
        MenuItem("6", "Backup and recovery", backup_menu, "b"),
        MenuItem("7", "System logs", logs_menu, "g"),
        MenuItem("8", "Regular user functions", user_menu, "f"),
    ]
    run_menu(f"ADMINISTRATOR MENU - {_current_id()}", items, help_topic="functions")


def user_management_menu() -> None:
    items = [
        MenuItem("1", "List all users", list_users_action, "l"),
        MenuItem("2", "Add user", add_user_action, "a"),
        MenuItem("3", "Update user", update_user_action, "u"),
        MenuItem("4", "Delete user", delete_user_action, "d"),
        MenuItem("5", "Grant / revoke administrator role", set_role_action, "r"),
    ]
    run_menu("USER MANAGEMENT", items, help_topic="input")


def list_users_action() -> None:
    print_header("ALL USERS")
    print_table([user.to_dict() for user in user_service.get_all_users()], USER_COLUMNS)


def add_user_action() -> None:
    print_header("ADD USER")
    form = _account_form()
    if form is None:
        return
    ok, message = user_service.register_user(*form)
    print_result(ok, message)


def update_user_action() -> None:
    print_header("UPDATE USER")
    student_id = ask("Student ID to update (! to cancel): ", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_result(False, "User not found.")
        return
    print_table([user.to_dict()], USER_COLUMNS)
    print("  Press Enter to keep the current value.")
    name = ask("New name: ", validator.validate_name, optional=True)
    tel = ask("New contact: ", validator.validate_tel, optional=True)
    password = read_password("New password (Enter to keep): ")
    if password == "":
        password = None
    ok, message = user_service.update_user(student_id, name=name, tel=tel, password=password)
    print_result(ok, message)


def delete_user_action() -> None:
    print_header("DELETE USER")
    student_id = ask("Student ID to delete (! to cancel): ", validator.validate_student_id)
    if student_id == _current_id():
        print_result(False, "You cannot delete the account you are logged in with.")
        return
    if not confirm(f"Are you sure you want to permanently delete user {student_id}?"):
        print("  Deletion cancelled.")
        return
    ok, message = user_service.delete_user(student_id)
    print_result(ok, message)


def set_role_action() -> None:
    print_header("USER PERMISSIONS")
    student_id = ask("Student ID (! to cancel): ", validator.validate_student_id)
    grant = confirm(f"Make user {student_id} an administrator? (answer n to make a regular user)")
    if not confirm(f"Confirm setting {student_id} to {'Administrator' if grant else 'Regular User'}?"):
        print("  Change cancelled.")
        return
    ok, message = user_service.set_user_role(student_id, grant)
    print_result(ok, message)


def book_management_menu() -> None:
    items = [
        MenuItem("1", "List all books", list_books_action, "l"),
        MenuItem("2", "Add book", add_book_action, "a"),
        MenuItem("3", "Update book", update_book_action, "u"),
        MenuItem("4", "Delete book", delete_book_action, "d"),
        MenuItem("5", "Search books", search_books_action, "s"),
        MenuItem("6", "Change stock quantity", update_stock_action, "k"),
    ]
    run_menu("BOOK MANAGEMENT", items, help_topic="input")


def list_books_action() -> None:
    print_header("ALL BOOKS")
    _print_books(book_service.get_all_books())


def add_book_action() -> None:
    print_header("ADD BOOK")
    title = ask("Title (1-30 chars): ", validator.validate_book_title)
    book_id = ask("Book ID (ISBN recommended, 1-30 chars): ", validator.validate_book_id)
    author = ask("Author (1-20 chars): ", validator.validate_author)
    category = ask("Category (optional, max 10 chars): ", validator.validate_category, optional=True)
    publisher = ask("Publisher (optional, max 30 chars): ", validator.validate_publisher, optional=True)
    publish_time = ask("Publication date (optional, YYYY-MM-DD): ", validator.validate_date, optional=True)
    stock = ask("Stock quantity (non-negative integer): ", validator.validate_stock)
    ok, message = book_service.add_book(title, book_id, author, category, publisher,
                                        publish_time, int(stock))
    print_result(ok, message)


def update_book_action() -> None:
    print_header("UPDATE BOOK")
    book_id = ask("Book ID to update (! to cancel): ", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_result(False, "Book not found.")
        return
    _print_books([book])
    print("  Press Enter to keep the current value.")
    title = ask("New title: ", validator.validate_book_title, optional=True)
    author = ask("New author: ", validator.validate_author, optional=True)
    category = ask("New category: ", validator.validate_category, optional=True)
    publisher = ask("New publisher: ", validator.validate_publisher, optional=True)
    publish_time = ask("New publication date (YYYY-MM-DD): ", validator.validate_date, optional=True)
    ok, message = book_service.update_book(book_id, title, author, category, publisher, publish_time)
    print_result(ok, message)


def delete_book_action() -> None:
    print_header("DELETE BOOK")
    book_id = ask("Book ID to delete (! to cancel): ", validator.validate_book_id)
    if not confirm(f"Are you sure you want to delete book {book_id}?"):
        print("  Deletion cancelled.")
        return
    ok, message = book_service.delete_book(book_id)
    print_result(ok, message)


def update_stock_action() -> None:
    print_header("CHANGE STOCK QUANTITY")
    book_id = ask("Book ID (! to cancel): ", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_result(False, "Book not found.")
        return
    print(f"  Current stock: {book.num_storage}, available: {book.num_can_borrow}")
    new_total = ask("New total stock quantity: ", validator.validate_stock)
    ok, message = book_service.update_stock(book_id, new_total)
    print_result(ok, message)


def circulation_menu() -> None:
    items = [
        MenuItem("1", "Active loans", active_loans_action, "l"),
        MenuItem("2", "Reservation queues", reservations_action, "v"),
        MenuItem("3", "Overdue loans", overdue_action, "o"),
        MenuItem("4", "Return a book for a user", admin_return_action, "r"),
        MenuItem("5", "Reserve a book for a user", admin_reserve_action, "b"),
    ]
    run_menu("CIRCULATION MANAGEMENT", items, help_topic="borrowing")


_LOAN_COLUMNS = [("StudentId", "Student ID"), ("BookId", "Book ID"), ("BookName", "Title"),
                 ("BorrowTime", "Borrowed"), ("DueDate", "Due"), ("Overdue", "Overdue")]


def active_loans_action() -> None:
    print_header("ACTIVE LOANS")
    print_table(borrow_service.list_active_loans(), _LOAN_COLUMNS)


def overdue_action() -> None:
    print_header("OVERDUE LOANS")
    print_table(borrow_service.list_overdue_loans(), _LOAN_COLUMNS)


def reservations_action() -> None:
    print_header("RESERVATION QUEUES")
    print_table(borrow_service.list_reservations(),
                [("BookId", "Book ID"), ("BookName", "Title"), ("QueueNumber", "Queue No."),
                 ("StudentId", "Student ID")])


def admin_return_action() -> None:
    print_header("RETURN BOOK FOR USER")
    student_id = ask("User student ID (! to cancel): ", validator.validate_student_id)
    book_id = ask("Book ID: ", validator.validate_book_id)
    ok, message = borrow_service.return_book(student_id, book_id)
    print_result(ok, message)


def admin_reserve_action() -> None:
    print_header("RESERVE BOOK FOR USER")
    student_id = ask("User student ID (! to cancel): ", validator.validate_student_id)
    book_id = ask("Book ID: ", validator.validate_book_id)
    ok, message = borrow_service.reserve_book(student_id, book_id)
    print_result(ok, message)


def statistics_menu() -> None:
    items = [
        MenuItem("1", "System summary", summary_action, "s"),
        MenuItem("2", "Low-stock books", low_stock_action, "w"),
        MenuItem("3", "Circulation frequency", frequency_action, "f"),
        MenuItem("4", "Generate statistical charts", charts_action, "c"),
    ]
    run_menu("SYSTEM STATISTICS", items, help_topic="functions")


def summary_action() -> None:
    print_header("SYSTEM SUMMARY")
    summary = stats_service.get_summary()
    if summary is None:
        print_result(False, "Statistics are unavailable. Please try again later.")
        return
    print(f"  Total book titles : {summary['total_books']}")
    print(f"  Total book copies : {summary['total_copies']}")
    print(f"  Total users       : {summary['total_users']}")
    print(f"  Current loans     : {summary['active_loans']}")
    print(f"  Reservations      : {summary['reservations']}")


def low_stock_action() -> None:
    print_header(f"BOOKS WITH STOCK BELOW {LOW_STOCK_THRESHOLD}")
    print_table(stats_service.get_low_stock_books(),
                [("BookId", "Book ID"), ("BookName", "Title"), ("NumStorage", "Stock")])


def frequency_action() -> None:
    print_header("CIRCULATION FREQUENCY")
    print_table(stats_service.get_circulation_frequency(),
                [("BookId", "Book ID"), ("BookName", "Title"), ("Frequency", "Loans")])


def charts_action() -> None:
    print_header("STATISTICAL CHARTS")
    paths = stats_service.generate_charts()
    if not paths:
        print_result(False, "No charts were generated (no data or matplotlib unavailable).")
        return
    for path in paths:
        print(f"  Saved: {path}")
    print_result(True, f"{len(paths)} chart(s) saved to {FILE_PATHS['charts_dir']}")


def data_menu() -> None:
    items = [
        MenuItem("1", "Export users to CSV", export_users_action, "e"),
        MenuItem("2", "Export books to JSON", export_books_action, "j"),
        MenuItem("3", "Import users (JSON/CSV)", import_users_action, "i"),
        MenuItem("4", "Import books (JSON/CSV)", import_books_action, "m"),
    ]
    run_menu("DATA IMPORT / EXPORT", items, help_topic="input")


def export_users_action() -> None:
    print_header("EXPORT USERS")
    path = import_export_service.export_users_csv(
        ask("Output file path (optional, Enter for default): ", optional=True))
    print_result(path is not None, f"Users exported to {path}" if path else "Export failed. See the log.")


def export_books_action() -> None:
    print_header("EXPORT BOOKS")
    path = import_export_service.export_books_json(
        ask("Output file path (optional, Enter for default): ", optional=True))
    print_result(path is not None, f"Books exported to {path}" if path else "Export failed. See the log.")


def import_users_action() -> None:
    print_header("IMPORT USERS")
    path = ask("Path to a .json or .csv file (! to cancel): ")
    ok, message = import_export_service.import_users(path)
    print_result(ok, message)


def import_books_action() -> None:
    print_header("IMPORT BOOKS")
    path = ask("Path to a .json or .csv file (! to cancel): ")
    ok, message = import_export_service.import_books(path)
    print_result(ok, message)


def backup_menu() -> None:
    items = [
        MenuItem("1", "Create backup now", backup_now_action, "b"),
        MenuItem("2", "Restore from backup", restore_action, "r"),
        MenuItem("3", "List backup files", list_backups_action, "l"),
    ]
    run_menu("BACKUP AND RECOVERY", items, help_topic="functions")


def backup_now_action() -> None:
    print_header("CREATE BACKUP")
    path = backup_service.create_backup()
    print_result(path is not None, f"Backup created: {path}" if path else "Backup failed. See the log.")


def restore_action() -> None:
    print_header("RESTORE DATABASE")
    path = ask("Path to the backup file (! to cancel): ")
    if not confirm("Restoring overwrites the current data (a safety backup is made first). Continue?"):
        print("  Restore cancelled.")
        return
    ok = backup_service.restore_backup(path)
    print_result(ok, "Database restored successfully." if ok else "Restore failed. See the log.")


def list_backups_action() -> None:
    print_header("BACKUP FILES")
    backups = backup_service.list_backups()
    if not backups:
        print("  (no backup files found)")
    for path in backups:
        print(f"  {path}")


def logs_menu() -> None:
    items = [MenuItem("1", "View latest log entries", view_logs_action, "v")]
    run_menu("SYSTEM LOGS", items, help_topic="functions")


def view_logs_action() -> None:
    print_header("LATEST LOG ENTRIES")
    try:
        with open(FILE_PATHS["log_file"], encoding="utf-8") as handle:
            lines = handle.readlines()
    except FileNotFoundError:
        print_result(False, "The log file does not exist yet.")
        return
    except PermissionError:
        print_result(False, "Permission denied when reading the log file.")
        return
    except OSError:
        print_result(False, "The log file could not be read.")
        return
    for line in lines[-30:]:
        print("  " + line.rstrip())
