"""Multi-level command-line menus for administrators and regular users."""
import os
from dataclasses import asdict

from cli.console import (
    MenuItem,
    confirm,
    pause,
    print_header,
    print_table,
    prompt_int,
    prompt_validated,
    read_input,
    read_password,
    run_menu,
    show_help,
)
from config.settings import FILE_PATHS, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import TABLE_NAMES, DatabaseError, db_manager
from utils.validators import validator

LOAN_COLUMNS = [
    ("BookId", "Book ID", 14), ("BookName", "Title", 28), ("BorrowTime", "Borrowed", 12),
    ("DueDate", "Due date", 12), ("Overdue", "Overdue", 8),
]
RESERVE_COLUMNS = [
    ("BookId", "Book ID", 14), ("BookName", "Title", 28), ("BookingState", "Queue #", 8),
]
HISTORY_COLUMNS = [
    ("BookId", "Book ID", 14), ("BookName", "Title", 28), ("BorrowTime", "Borrowed", 12),
    ("ReturnTime", "Returned", 12),
]
BOOK_COLUMNS = [
    ("bookId", "Book ID", 14), ("bookName", "Title", 28), ("author", "Author", 16),
    ("category", "Category", 10), ("publisher", "Publisher", 16), ("numStorage", "Stock", 6),
    ("numCanBorrow", "Available", 9), ("numBooked", "Reserved", 8),
]
STATUS_LOAN_COLUMNS = [
    ("StudentId", "Student ID", 14), ("BorrowTime", "Borrowed", 12),
    ("DueDate", "Due date", 12), ("Overdue", "Overdue", 8),
]
STATUS_RESERVE_COLUMNS = [
    ("StudentId", "Student ID", 14), ("BookingState", "Queue #", 8),
]
USER_COLUMNS = [
    ("studentId", "Student ID", 14), ("name", "Name", 20), ("tel", "Contact", 22),
    ("role", "Role", 14), ("createTime", "Created", 20),
]
ACTIVE_LOAN_COLUMNS = [
    ("StudentId", "Student ID", 14), ("BookId", "Book ID", 14), ("BookName", "Title", 26),
    ("BorrowTime", "Borrowed", 12), ("DueDate", "Due date", 12), ("Overdue", "Overdue", 8),
]
QUEUE_COLUMNS = [
    ("BookId", "Book ID", 14), ("BookName", "Title", 26), ("BookingState", "Queue #", 8),
    ("StudentId", "Student ID", 14),
]


# ----- shared helpers ----------------------------------------------------------
def _current_student_id():
    return auth_service.current_user.studentId


def _show_result(result):
    ok, msg = result
    print(f"\n  {'[OK] ' if ok else '[ERROR] '}{msg}")
    pause()


def _prompt_new_password():
    while True:
        first = read_password("Password")
        ok, msg = validator.validate_password(first)
        if not ok:
            print(f"  Invalid input: {msg}")
            continue
        second = read_password("Confirm password")
        if second == first:
            return first
        print("  Passwords do not match. Please try again.")


def _ask_update(label, check, clearable=False):
    """Ask for a new value. Blank keeps the current value (None); '-' clears (if allowed)."""
    hint = " (blank = keep" + (", - = clear" if clearable else "") + ")"
    while True:
        raw = read_input(f"{label}{hint}: ")
        if not raw:
            return None
        if clearable and raw == "-":
            return ""
        ok, msg = check(raw)
        if ok:
            return raw
        print(f"  Invalid input: {msg}")


def _print_book(book):
    print_header(f"BOOK: {book.bookName}")
    details = [
        ("Book ID", book.bookId), ("Title", book.bookName), ("Author", book.author),
        ("Category", book.category or "-"), ("Publisher", book.publisher or "-"),
        ("Publication date", book.publishTime or "-"), ("Total copies", book.numStorage),
        ("Available now", book.numCanBorrow), ("Reservations", book.numBooked),
    ]
    for label, value in details:
        print(f"  {label:<18}: {value}")


def _collect_registration():
    print_header("USER REGISTRATION")
    sid = prompt_validated("Student ID", validator.validate_student_id)
    name = prompt_validated("Name (1-20 characters)", validator.validate_name)
    password = _prompt_new_password()
    tel = prompt_validated("Contact phone/email", validator.validate_tel, optional=True)
    return sid, name, password, tel


# ----- authentication -------------------------------------------------------------
def login_flow():
    print_header("LOG IN")
    sid = prompt_validated("Student ID", validator.validate_student_id)
    password = read_password("Password")
    ok, msg = auth_service.login(sid, password)
    print(f"  {msg}")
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


def register_flow():
    sid, name, password, tel = _collect_registration()
    _show_result(user_service.register_user(sid, name, password, tel))


def system_info_flow():
    print_header("SYSTEM INFORMATION")
    print("  Application     : Library Management System")
    print("  Database mode   : SQLite")
    print(f"  Database file   : {db_manager.db_path}")
    status = "OK" if db_manager.test_connection() else "UNAVAILABLE"
    print(f"  Connection      : {status}")
    for table in TABLE_NAMES:
        try:
            columns = db_manager.describe_table(table)
        except (DatabaseError, ValueError):
            print(f"\n  Table '{table}': not accessible")
            continue
        print(f"\n  Table '{table}' ({len(columns)} columns):")
        for column in columns:
            key = "PRIMARY KEY" if column["pk"] else ""
            print(f"    {column['name']:<14} {(column['type'] or ''):<14} {key}")
    pause()


# ----- regular user functions --------------------------------------------------
def borrow_flow():
    bid = prompt_validated("Book ID", validator.validate_book_id)
    _show_result(borrow_service.borrow_book(_current_student_id(), bid))


def return_flow():
    bid = prompt_validated("Book ID", validator.validate_book_id)
    _show_result(borrow_service.return_book(_current_student_id(), bid))


def reserve_flow():
    bid = prompt_validated("Book ID", validator.validate_book_id)
    _show_result(borrow_service.reserve_book(_current_student_id(), bid))


def cancel_reservation_flow():
    bid = prompt_validated("Book ID", validator.validate_book_id)
    _show_result(borrow_service.cancel_reservation(_current_student_id(), bid))


def my_history_flow():
    history = borrow_service.get_user_history(_current_student_id())
    print_header("MY CIRCULATION HISTORY")
    print("Currently borrowed:")
    print_table(history["borrowed"], LOAN_COLUMNS)
    print("\nActive reservations:")
    print_table(history["reserved"], RESERVE_COLUMNS)
    print("\nPast records (returned):")
    print_table(history["returned"], HISTORY_COLUMNS)
    pause()


def book_status_flow():
    bid = prompt_validated("Book ID", validator.validate_book_id)
    status = borrow_service.get_book_status(bid)
    if status is None:
        print("  Book not found.")
        pause()
        return
    _print_book(status["book"])
    print("\n  Currently on loan:")
    print_table(status["loans"], STATUS_LOAN_COLUMNS)
    print("\n  Reservation queue:")
    print_table(status["reservations"], STATUS_RESERVE_COLUMNS)
    pause()


def search_books_flow():
    print_header("BOOK SEARCH (leave a field blank to skip it)")
    title = prompt_validated("Title keyword (fuzzy)",
                             lambda t: validator.validate_text(t, "Title", 1, 30), optional=True)
    author = prompt_validated("Author (exact)",
                              lambda t: validator.validate_text(t, "Author", 1, 20), optional=True)
    category = prompt_validated("Category (exact)",
                                lambda t: validator.validate_text(t, "Category", 1, 10), optional=True)
    publisher = prompt_validated("Publisher (exact)",
                                 lambda t: validator.validate_text(t, "Publisher", 1, 30), optional=True)
    book_id = prompt_validated("Book ID (exact)", validator.validate_book_id, optional=True)
    books = book_service.search_books(title=title, author=author, category=category,
                                      publisher=publisher, book_id=book_id)
    print(f"\n  {len(books)} book(s) found.")
    print_table([asdict(book) for book in books], BOOK_COLUMNS)
    pause()


def change_password_flow():
    old = read_password("Current password")
    new = _prompt_new_password()
    _show_result(auth_service.change_password(old, new))


# ----- administrator: users -----------------------------------------------------
def list_users_flow():
    rows = []
    for user in user_service.get_all_users():
        rows.append({
            "studentId": user.studentId, "name": user.name, "tel": user.tel or "-",
            "role": "Administrator" if user.is_admin else "Regular user",
            "createTime": user.createTime,
        })
    print_header("ALL USERS")
    print_table(rows, USER_COLUMNS)
    pause()


def admin_add_user_flow():
    sid, name, password, tel = _collect_registration()
    ok, msg = user_service.register_user(sid, name, password, tel)
    print(f"\n  {'[OK] ' if ok else '[ERROR] '}{msg}")
    if ok and confirm("Grant administrator privileges to this user?"):
        _show_result(user_service.set_admin_flag(sid, True))
    else:
        pause()


def update_user_flow():
    sid = prompt_validated("Student ID to update", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
        pause()
        return
    role = "Administrator" if user.is_admin else "Regular user"
    print(f"  Name: {user.name} | Contact: {user.tel or '-'} | Role: {role}")
    name = _ask_update("New name (1-20 characters)", validator.validate_name)
    tel = _ask_update("New contact", validator.validate_tel, clearable=True)
    password = _prompt_new_password() if confirm("Change this user's password?") else None
    if name is None and tel is None and password is None:
        print("  No changes made.")
        pause()
        return
    if not confirm("Save these changes?"):
        print("  Update cancelled.")
        pause()
        return
    _show_result(user_service.update_user(sid, name=name, tel=tel, password=password))


def delete_user_flow():
    sid = prompt_validated("Student ID to delete", validator.validate_student_id)
    if sid == _current_student_id():
        print("  You cannot delete the account you are logged in with.")
        pause()
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
        pause()
        return
    if not confirm(f"Delete user '{user.name}' ({sid})? Pending reservations will be cancelled"):
        print("  Deletion cancelled.")
        pause()
        return
    _show_result(user_service.delete_user(sid))


def change_permission_flow():
    sid = prompt_validated("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
        pause()
        return
    current_role = "Administrator" if user.is_admin else "Regular user"
    print(f"  Current role of '{user.name}': {current_role}")
    role = prompt_int("New role (1 = administrator, 0 = regular user)", 0, 1)
    make_admin = role == 1
    if sid == _current_student_id() and not make_admin:
        print("  You cannot remove your own administrator privileges.")
        pause()
        return
    if make_admin == user.is_admin:
        print("  The user already has that permission level.")
        pause()
        return
    if not confirm("Apply this permission change?"):
        print("  Change cancelled.")
        pause()
        return
    _show_result(user_service.set_admin_flag(sid, make_admin))


# ----- administrator: books ---------------------------------------------------
def list_books_flow():
    print_header("ALL BOOKS")
    print_table([asdict(book) for book in book_service.get_all_books()], BOOK_COLUMNS)
    pause()


def add_book_flow():
    print_header("ADD BOOK")
    bid = prompt_validated("Book ID (1-30 characters, ISBN recommended)", validator.validate_book_id)
    title = prompt_validated("Title (1-30 characters)",
                             lambda t: validator.validate_text(t, "Title", 1, 30))
    author = prompt_validated("Author (1-20 characters)",
                              lambda t: validator.validate_text(t, "Author", 1, 20))
    category = prompt_validated("Category (max 10 characters)",
                                lambda t: validator.validate_optional_text(t, "Category", 10),
                                optional=True)
    publisher = prompt_validated("Publisher (max 30 characters)",
                                 lambda t: validator.validate_optional_text(t, "Publisher", 30),
                                 optional=True)
    publish_date = prompt_validated("Publication date (YYYY-MM-DD)", validator.validate_optional_date,
                                    optional=True)
    stock = prompt_int("Stock quantity", 0)
    _show_result(book_service.add_book(
        book_name=title, book_id=bid, auth=author, category=category,
        publisher=publisher, publish_time=publish_date, num_storage=stock,
    ))


def modify_book_flow():
    bid = prompt_validated("Book ID to modify", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  Book not found.")
        pause()
        return
    _print_book(book)
    print("\n  Enter new values; leave a field blank to keep its current value.")
    title = _ask_update("Title (1-30 characters)", lambda t: validator.validate_text(t, "Title", 1, 30))
    author = _ask_update("Author (1-20 characters)", lambda t: validator.validate_text(t, "Author", 1, 20))
    category = _ask_update("Category (max 10)",
                           lambda t: validator.validate_optional_text(t, "Category", 10), clearable=True)
    publisher = _ask_update("Publisher (max 30)",
                            lambda t: validator.validate_optional_text(t, "Publisher", 30), clearable=True)
    publish_date = _ask_update("Publication date (YYYY-MM-DD)", validator.validate_optional_date,
                               clearable=True)
    stock = _ask_update("Stock quantity", validator.validate_non_negative_int)
    if all(value is None for value in (title, author, category, publisher, publish_date, stock)):
        print("  No changes made.")
        pause()
        return
    if not confirm("Save these changes?"):
        print("  Update cancelled.")
        pause()
        return
    _show_result(book_service.update_book(
        bid, book_name=title, auth=author, category=category, publisher=publisher,
        publish_time=publish_date, num_storage=stock,
    ))


def delete_book_flow():
    bid = prompt_validated("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  Book not found.")
        pause()
        return
    if not confirm(f"Delete '{book.bookName}' ({bid})? Its circulation history will also be removed"):
        print("  Deletion cancelled.")
        pause()
        return
    _show_result(book_service.delete_book(bid))


# ----- administrator: circulation ----------------------------------------------
def borrow_for_student_flow():
    sid = prompt_validated("Student ID", validator.validate_student_id)
    bid = prompt_validated("Book ID", validator.validate_book_id)
    _show_result(borrow_service.borrow_book(sid, bid))


def return_for_student_flow():
    sid = prompt_validated("Student ID", validator.validate_student_id)
    bid = prompt_validated("Book ID", validator.validate_book_id)
    _show_result(borrow_service.return_book(sid, bid))


def active_loans_flow():
    print_header("ACTIVE LOANS")
    print_table(borrow_service.list_active_loans(), ACTIVE_LOAN_COLUMNS)
    pause()


def overdue_loans_flow():
    loans = [loan for loan in borrow_service.list_active_loans() if loan.get("Overdue") == "Yes"]
    print_header("OVERDUE LOANS")
    print_table(loans, ACTIVE_LOAN_COLUMNS)
    pause()


def reservation_queues_flow():
    print_header("RESERVATION QUEUES")
    print_table(borrow_service.list_reservations(), QUEUE_COLUMNS)
    pause()


# ----- administrator: statistics -------------------------------------------------
def overview_flow():
    print_header("LIBRARY OVERVIEW")
    summary = stats_service.get_summary()
    if not summary:
        print("  Statistics are unavailable right now.")
    for label, value in summary.items():
        print(f"  {label:<26}: {value}")
    pause()


def low_stock_flow():
    print_header(f"BOOKS WITH INSUFFICIENT STOCK (fewer than {LOW_STOCK_THRESHOLD} copies)")
    print_table(stats_service.get_low_stock_books(),
                [("BookId", "Book ID", 14), ("BookName", "Title", 32), ("NumStorage", "Stock", 8)])
    pause()


def frequency_flow():
    print_header("CIRCULATION FREQUENCY (most circulated first)")
    print_table(stats_service.get_circulation_frequency(),
                [("BookId", "Book ID", 14), ("BookName", "Title", 32), ("Frequency", "Circulations", 12)])
    pause()


def charts_flow():
    print_header("STATISTICAL CHARTS")
    paths = stats_service.generate_charts()
    if not paths:
        print("  No charts were generated (no data or matplotlib unavailable).")
    for path in paths:
        print(f"  Saved: {path}")
    pause()


# ----- administrator: data management ------------------------------------------
def _ask_path(label):
    text = read_input(f"{label} (blank = default location): ")
    return text or None


def _ask_required_path(label):
    return prompt_validated(label, lambda t: (bool(t), "A file path is required."))


def export_users_csv_flow():
    _show_result(data_io_service.export_users_csv(_ask_path("Output CSV file")))


def export_users_json_flow():
    _show_result(data_io_service.export_users_json(_ask_path("Output JSON file")))


def export_books_json_flow():
    _show_result(data_io_service.export_books_json(_ask_path("Output JSON file")))


def export_books_csv_flow():
    _show_result(data_io_service.export_books_csv(_ask_path("Output CSV file")))


def import_users_flow():
    path = _ask_required_path("Path to user file (.json or .csv)")
    if confirm("Import the users from this file?"):
        _show_result(data_io_service.import_users(path))
    else:
        print("  Import cancelled.")
        pause()


def import_books_flow():
    path = _ask_required_path("Path to book file (.json or .csv)")
    if confirm("Import the books from this file?"):
        _show_result(data_io_service.import_books(path))
    else:
        print("  Import cancelled.")
        pause()


def backup_flow():
    path = backup_service.backup_database()
    if path:
        print(f"\n  [OK] Backup created: {path}")
    else:
        print("\n  [ERROR] Backup failed. See the system log for details.")
    pause()


def restore_flow():
    print_header("RESTORE DATABASE")
    backups = backup_service.list_backups()
    if not backups:
        print("  No backup files found in data/backup.")
        pause()
        return
    for index, path in enumerate(backups[:10], start=1):
        print(f"  {index}. {path}")
    path = _ask_required_path("Backup file path (copy from the list above)")
    if not confirm("This will overwrite the current database. Continue?"):
        print("  Restore cancelled.")
        pause()
        return
    _show_result(backup_service.restore_database(path))


def view_log_flow():
    print_header("SYSTEM LOG (last 20 entries)")
    path = os.path.join(FILE_PATHS["log_dir"], "system.log")
    try:
        with open(path, encoding="utf-8") as handle:
            lines = handle.readlines()[-20:]
    except FileNotFoundError:
        print("  No log file has been created yet.")
    except PermissionError:
        print("  Permission denied while reading the log file.")
    except OSError:
        print("  The log file could not be read.")
    else:
        for line in lines:
            print("  " + line.rstrip())
    pause()


# ----- menus ------------------------------------------------------------------
def book_management_menu():
    run_menu("BOOK MANAGEMENT", [
        MenuItem("l", "List all books", list_books_flow),
        MenuItem("a", "Add a book", add_book_flow),
        MenuItem("e", "Modify book information", modify_book_flow),
        MenuItem("x", "Delete a book", delete_book_flow),
        MenuItem("s", "Search books", search_books_flow),
    ])


def user_management_menu():
    run_menu("USER MANAGEMENT", [
        MenuItem("l", "List all users", list_users_flow),
        MenuItem("a", "Add a user", admin_add_user_flow),
        MenuItem("e", "Update user information", update_user_flow),
        MenuItem("x", "Delete a user", delete_user_flow),
        MenuItem("p", "Change user permission", change_permission_flow),
    ])


def circulation_menu():
    run_menu("CIRCULATION MANAGEMENT", [
        MenuItem("w", "Borrow a book for a student", borrow_for_student_flow),
        MenuItem("y", "Return a book for a student", return_for_student_flow),
        MenuItem("l", "View active loans", active_loans_flow),
        MenuItem("o", "View overdue loans", overdue_loans_flow),
        MenuItem("q", "View reservation queues", reservation_queues_flow),
    ])


def stats_menu():
    run_menu("SYSTEM STATISTICS", [
        MenuItem("o", "Overview", overview_flow),
        MenuItem("l", "Books with insufficient stock", low_stock_flow),
        MenuItem("f", "Circulation frequency", frequency_flow),
        MenuItem("c", "Generate statistical charts", charts_flow),
    ])


def data_menu():
    run_menu("DATA IMPORT / EXPORT AND BACKUP", [
        MenuItem("u", "Export users (CSV)", export_users_csv_flow),
        MenuItem("j", "Export users (JSON)", export_users_json_flow),
        MenuItem("k", "Export books (JSON)", export_books_json_flow),
        MenuItem("v", "Export books (CSV)", export_books_csv_flow),
        MenuItem("i", "Import users (JSON/CSV)", import_users_flow),
        MenuItem("m", "Import books (JSON/CSV)", import_books_flow),
        MenuItem("z", "Backup database", backup_flow),
        MenuItem("r", "Restore database from backup", restore_flow),
        MenuItem("t", "List backup files", _list_backups_flow),
        MenuItem("g", "View system log", view_log_flow),
    ])


def _list_backups_flow():
    print_header("BACKUP FILES")
    backups = backup_service.list_backups()
    if not backups:
        print("  No backup files found.")
    for path in backups:
        print(f"  {path}")
    pause()


def user_menu():
    user = auth_service.current_user
    name = user.name if user else ""
    run_menu(f"USER MENU - {name}", [
        MenuItem("o", "Borrow a book", borrow_flow),
        MenuItem("n", "Return a book", return_flow),
        MenuItem("v", "Reserve an out-of-stock book", reserve_flow),
        MenuItem("c", "Cancel a reservation", cancel_reservation_flow),
        MenuItem("m", "My borrowing history", my_history_flow),
        MenuItem("s", "Search books", search_books_flow),
        MenuItem("t", "Book status and circulation", book_status_flow),
        MenuItem("p", "Change my password", change_password_flow),
    ], back_label="Logout")


def admin_menu():
    user = auth_service.current_user
    name = user.name if user else ""
    run_menu(f"ADMINISTRATOR MENU - {name}", [
        MenuItem("u", "User management", user_management_menu),
        MenuItem("k", "Book management", book_management_menu),
        MenuItem("c", "Circulation management", circulation_menu),
        MenuItem("a", "System statistics", stats_menu),
        MenuItem("d", "Data import/export and backup", data_menu),
        MenuItem("r", "Regular user functions", user_menu),
    ], back_label="Logout")


def main_menu():
    run_menu("MAIN MENU - Library Management System", [
        MenuItem("l", "Log in", login_flow),
        MenuItem("r", "Register a new account", register_flow),
        MenuItem("i", "System information", system_info_flow),
        MenuItem("g", "Help and guide", show_help),
    ], back_label="Exit system")
