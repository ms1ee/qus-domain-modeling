"""Multi-level command-line menus for the Library Management System."""

import os

from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui.console import (
    CancelOperation,
    ExitProgram,
    MenuItem,
    ask,
    confirm,
    pause,
    print_rows,
    run_menu,
)
from utils.backup import backup_manager
from utils.chart_generator import chart_generator
from utils.data_io import data_io
from utils.database import DatabaseError, db_manager
from utils.validators import validator

BOOK_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"),
                ("Category", "Category"), ("Publisher", "Publisher"),
                ("PublishTime", "Published"), ("NumStorage", "Stock"),
                ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved")]
USER_COLUMNS = [("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
                ("tel", "Contact")]
LOAN_COLUMNS = [("RecordId", "Rec"), ("StudentId", "Student ID"), ("Name", "Name"),
                ("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
                ("DueDate", "Due"), ("Overdue", "Overdue")]
SIMPLE_LOAN_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"),
                       ("BorrowTime", "Borrowed"), ("DueDate", "Due"), ("Overdue", "Overdue")]

MAIN_HELP = ("Enter a menu number or its shortcut letter.\n"
             "0 = back to previous menu, ? = help, q = quit the system at any time.\n"
             "At any input prompt type 'cancel' to abort the current operation.")

MAIN_HELP_TEXT = {
    "formats": (
        "Input format instructions:\n"
        "  Student ID : 1-20 letters or digits, no spaces or special characters.\n"
        "  Name       : 1-20 characters; letters (Chinese or English), digits, spaces, '.', '-', apostrophe.\n"
        "  Password   : 6-40 characters.\n"
        "  Contact    : optional; phone (digits, +, -, parentheses) or e-mail address.\n"
        "  Book ID    : 1-30 letters, digits, '-', '_' or '.' (must be unique).\n"
        "  Title      : 1-30 characters; Author 1-20; Publisher 1-30; Category 1-10 (optional).\n"
        "  Dates      : YYYY-MM-DD and must be a real calendar date.\n"
        "  Stock      : a whole number, 0 or greater.\n"
        "  Export/import files must end with .csv or .json."),
    "functions": (
        "Function descriptions:\n"
        "  Login/Register : access your account; regular users and administrators get different menus.\n"
        "  Borrow         : borrow a copy (max 5 books for users, 10 for administrators; max 2 copies of one title).\n"
        "  Return         : return a borrowed copy and move the reservation queue forward.\n"
        "  Reserve        : join the waiting queue for a book that is out of stock.\n"
        "  History/Search : view your records, search books by title, author, category, ID or publisher.\n"
        "  Admin          : manage users and books, circulation, statistics, data import/export, backups."),
    "shortcuts": (
        "Shortcut keys:\n"
        "  Numbers or letters shown in each menu select an option (e.g. '1' or 'b').\n"
        "  0 = back to the previous menu;  ? = help for the current menu;  q = quit the system.\n"
        "  'cancel' = abort the current input or operation.\n"
        "  Enter on an empty prompt keeps the current value when editing."),
}


def _current_id():
    if auth_service.current_user is None:
        raise CancelOperation()
    return auth_service.current_user.student_id


def _user_row(user) -> dict:
    return {"StudentId": user.student_id, "Name": user.name,
            "Role": "Administrator" if user.is_admin_user else "Regular user",
            "tel": user.tel or ""}


def _export_name_path(default_name):
    raw = ask(f"File name or path (.csv/.json) [default: {default_name}]: ",
              _validate_file_name, allow_empty=True)
    if not raw:
        raw = default_name
    if not os.path.dirname(raw):
        raw = os.path.join(FILE_PATHS["export_dir"], raw)
    return raw


def _validate_file_name(value):
    if value.lower().endswith((".csv", ".json")):
        return True, ""
    return False, "File must end with .csv or .json."


def _nonempty(value):
    return (True, "") if value.strip() else (False, "Value cannot be empty.")


def _ask_update(label, current, validator_func, clearable=True):
    shown = "-" if current in (None, "") else current

    def check(value):
        if value == "-" and clearable:
            return True, ""
        return validator_func(value)

    raw = ask(f"{label} [{shown}]: ", check, allow_empty=True)
    if raw == "":
        return None
    if raw == "-" and clearable:
        return ""
    return raw


# ---------------------------------------------------------------- main menu

def run_main_menu():
    items = [
        MenuItem("1", "l", "User login", _login_flow),
        MenuItem("2", "r", "User registration", _register_flow),
        MenuItem("3", "i", "System information", show_system_info),
        MenuItem("4", "h", "Help", _help_menu),
        MenuItem("5", "x", "Exit system", _exit_system),
    ]
    run_menu("Library Management System - Main Menu", items, MAIN_HELP)


def _exit_system():
    raise ExitProgram()


def _login_flow():
    sid = ask("Student ID: ", validator.validate_student_id)
    password = ask("Password: ", validator.validate_password, secret=True)
    ok, message = auth_service.login(sid, password)
    print(message)
    if not ok:
        return
    try:
        if auth_service.current_user.is_admin_user:
            admin_menu()
        else:
            user_menu()
    finally:
        auth_service.logout()
        print("You have been logged out.")


def _register_flow():
    print("Create a new account (type 'cancel' at any prompt to abort).")
    sid = ask("Student ID (1-20 letters/digits): ", validator.validate_student_id)
    name = ask("Name: ", validator.validate_name)
    password = ask("Password (6-40 characters): ", validator.validate_password, secret=True)
    confirm_password = ask("Confirm password: ", secret=True)
    if confirm_password != password:
        print("Passwords do not match. Registration cancelled.")
        return
    tel = ask("Contact (phone or e-mail, optional): ", validator.validate_tel, allow_empty=True)
    ok, message = user_service.register_user(sid, name, password, tel or None)
    print(message)


def show_system_info():
    print("\n--- System information ---")
    print(f"Database mode : {db_mode_manager.mode}")
    print(f"Database file : {db_manager.db_path}")
    print("Connection    : " + ("OK" if db_manager.test_connection() else "FAILED"))
    for table, columns in db_manager.describe_tables().items():
        try:
            count = db_manager.execute_query(f"SELECT COUNT(*) AS c FROM {table}")[0]["c"]
        except (DatabaseError, IndexError):
            count = "unavailable"
        print(f"Table '{table}' ({count} rows):")
        for col in columns:
            flags = []
            if col["pk"]:
                flags.append("PK")
            if col["notnull"]:
                flags.append("NOT NULL")
            print(f"    {col['name']:<14} {col['type']:<14} {' '.join(flags)}")
    print(f"Periodic backup: {'running' if backup_manager.is_periodic_running() else 'stopped'}")


def _help_menu():
    items = [
        MenuItem("1", "f", "Input format instructions", lambda: _show_help("formats")),
        MenuItem("2", "n", "Function descriptions", lambda: _show_help("functions")),
        MenuItem("3", "s", "Shortcut keys", lambda: _show_help("shortcuts")),
    ]
    run_menu("Help", items, MAIN_HELP)


def _show_help(topic):
    print(MAIN_HELP_TEXT[topic])
    pause()


# ---------------------------------------------------------------- user menu

def user_menu():
    items = [
        MenuItem("1", "b", "Borrow a book", _borrow),
        MenuItem("2", "n", "Return a book", _return),
        MenuItem("3", "r", "Reserve an out-of-stock book", _reserve),
        MenuItem("4", "m", "My circulation history", _my_history),
        MenuItem("5", "s", "Search books", search_menu),
        MenuItem("6", "c", "Book status", _book_status),
        MenuItem("7", "l", "Cancel a reservation", _cancel_reservation),
        MenuItem("8", "p", "Change my password", _change_own_password),
    ]
    run_menu("User Menu", items, MAIN_HELP)


def _borrow():
    sid = _current_id()
    bid = ask("Book ID to borrow: ", validator.validate_book_id)
    print(borrow_service.borrow_book(sid, bid)[1])


def _return():
    sid = _current_id()
    bid = ask("Book ID to return: ", validator.validate_book_id)
    print(borrow_service.return_book(sid, bid)[1])


def _reserve():
    sid = _current_id()
    bid = ask("Book ID to reserve: ", validator.validate_book_id)
    print(borrow_service.reserve_book(sid, bid)[1])


def _cancel_reservation():
    sid = _current_id()
    bid = ask("Book ID of the reservation to cancel: ", validator.validate_book_id)
    print(borrow_service.cancel_reservation(sid, bid)[1])


def _my_history():
    sid = _current_id()
    history = borrow_service.get_user_history(sid)
    print("\n-- Currently borrowed --")
    print_rows(history["borrowing"], SIMPLE_LOAN_COLUMNS)
    print("\n-- Reservations (waiting queue) --")
    print_rows(history["reserved"], [("BookId", "Book ID"), ("BookName", "Title"),
                                     ("BookingState", "Queue No.")])
    print("\n-- Returned records --")
    print_rows(history["returned"], [("BookId", "Book ID"), ("BookName", "Title"),
                                     ("BorrowTime", "Borrowed"), ("ReturnTime", "Returned")])


def _book_status():
    bid = ask("Book ID: ", validator.validate_book_id)
    status = borrow_service.get_book_status(bid)
    if status is None:
        print("Book not found.")
        return
    book = status["book"]
    print(f"\n'{book.book_name}' by {book.author} | Publisher: {book.publisher or '-'} | "
          f"Published: {book.publish_time or '-'} | Category: {book.category or '-'}")
    print(f"Stock: {book.num_storage} | Available: {book.num_can_borrow} | "
          f"Reserved: {book.num_booking}")
    print("\n-- Current loans --")
    print_rows(status["loans"], [("StudentId", "Student ID"), ("Name", "Name"),
                                 ("BorrowTime", "Borrowed"), ("DueDate", "Due"),
                                 ("Overdue", "Overdue")])
    print("\n-- Reservation queue --")
    print_rows(status["queue"], [("Position", "No."), ("StudentId", "Student ID"),
                                 ("Name", "Name")])


def _change_own_password():
    sid = _current_id()
    password = ask("New password (6-40 characters): ", validator.validate_password, secret=True)
    confirm_password = ask("Confirm new password: ", secret=True)
    if password != confirm_password:
        print("Passwords do not match.")
        return
    print(user_service.update_user(sid, password=password)[1])


# ---------------------------------------------------------------- admin menu

def admin_menu():
    items = [
        MenuItem("1", "u", "User management", user_management_menu),
        MenuItem("2", "k", "Book management", book_management_menu),
        MenuItem("3", "g", "Circulation management", circulation_menu),
        MenuItem("4", "t", "System statistics", statistics_menu),
        MenuItem("5", "d", "Data import / export", data_menu),
        MenuItem("6", "p", "Backup and recovery", backup_menu),
        MenuItem("7", "f", "Regular user functions", user_menu),
    ]
    run_menu("Administrator Menu", items, MAIN_HELP)


def search_menu():
    items = [
        MenuItem("1", "t", "Search by title (fuzzy)", lambda: _search_books("title")),
        MenuItem("2", "a", "Search by author (exact)", lambda: _search_books("author")),
        MenuItem("3", "c", "Filter by category", lambda: _search_books("category")),
        MenuItem("4", "i", "Search by book ID (exact)", lambda: _search_books("id")),
        MenuItem("5", "p", "Search by publisher", lambda: _search_books("publisher")),
        MenuItem("6", "l", "List all books", _list_books),
    ]
    run_menu("Book Search", items, MAIN_HELP)


def _search_books(kind):
    if kind == "title":
        keyword = ask("Title keyword: ", validator.validate_book_name)
        books = book_service.search_by_title(keyword)
    elif kind == "author":
        author = ask("Author name: ", validator.validate_author)
        books = book_service.search_by_author(author)
    elif kind == "category":
        category = ask("Category: ", validator.validate_category)
        books = book_service.search_by_category(category)
    elif kind == "id":
        bid = ask("Book ID: ", validator.validate_book_id)
        found = book_service.search_by_id(bid)
        books = [found] if found else []
    else:
        publisher = ask("Publisher: ", validator.validate_publisher)
        books = book_service.search_by_publisher(publisher)
    print_rows([b.to_row() for b in books], BOOK_COLUMNS)


def _list_books():
    print_rows([b.to_row() for b in book_service.get_all_books()], BOOK_COLUMNS)


def book_management_menu():
    items = [
        MenuItem("1", "a", "Add a book", _add_book),
        MenuItem("2", "e", "Update book information", _update_book),
        MenuItem("3", "x", "Delete a book", _delete_book),
        MenuItem("4", "s", "Search books", search_menu),
        MenuItem("5", "l", "List all books", _list_books),
        MenuItem("6", "b", "Book status and circulation", _book_status),
    ]
    run_menu("Book Management", items, MAIN_HELP)


def _add_book():
    title = ask("Title (1-30 characters): ", validator.validate_book_name)
    bid = ask("Book ID (ISBN recommended, unique): ", validator.validate_book_id)
    author = ask("Author (1-20 characters): ", validator.validate_author)
    category = ask("Category (optional): ", validator.validate_category, allow_empty=True)
    publisher = ask("Publisher (optional): ", validator.validate_publisher, allow_empty=True)
    publish_time = ask("Publication date YYYY-MM-DD (optional): ",
                       validator.validate_optional_date, allow_empty=True)
    stock = ask("Stock quantity: ", validator.validate_non_negative_int)
    ok, message = book_service.add_book(title, bid, author, category or None,
                                        publisher or None, publish_time or None, stock)
    print(message)


def _update_book():
    bid = ask("Book ID to update: ", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("Book not found.")
        return
    print(f"Editing '{book.book_name}'. Press Enter to keep a value; "
          "type '-' to clear an optional field.")
    title = _ask_update("Title", book.book_name, validator.validate_book_name, clearable=False)
    author = _ask_update("Author", book.author, validator.validate_author, clearable=False)
    category = _ask_update("Category", book.category, validator.validate_category)
    publisher = _ask_update("Publisher", book.publisher, validator.validate_publisher)
    publish_time = _ask_update("Publication date (YYYY-MM-DD)", book.publish_time,
                               validator.validate_optional_date)
    stock = _ask_update("Stock quantity", book.num_storage,
                        validator.validate_non_negative_int, clearable=False)
    ok, message = book_service.update_book(bid, book_name=title, auth=author,
                                           category=category, publisher=publisher,
                                           publish_time=publish_time, num_storage=stock)
    print(message)


def _delete_book():
    bid = ask("Book ID to delete: ", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("Book not found.")
        return
    if not confirm(f"Delete '{book.book_name}' ({bid})? This cannot be undone"):
        print("Deletion cancelled.")
        return
    print(book_service.delete_book(bid)[1])


def user_management_menu():
    items = [
        MenuItem("1", "l", "List all users", _list_users),
        MenuItem("2", "v", "View user details", _view_user),
        MenuItem("3", "e", "Edit user information", _edit_user),
        MenuItem("4", "x", "Delete user", _delete_user),
        MenuItem("5", "p", "Change user permission (administrator flag)", _change_permission),
        MenuItem("6", "a", "Add a new user", _register_flow),
    ]
    run_menu("User Management", items, MAIN_HELP)


def _list_users():
    print_rows([_user_row(u) for u in user_service.get_all_users()], USER_COLUMNS)


def _view_user():
    sid = ask("Student ID: ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        return
    print_rows([_user_row(user)], USER_COLUMNS)
    print(f"Created: {user.create_time or '-'} | Updated: {user.update_time or '-'}")


def _edit_user():
    sid = ask("Student ID to edit: ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        return
    name = _ask_update("Name", user.name, validator.validate_name, clearable=False)
    password = ask("New password (Enter to keep): ", validator.validate_password,
                   allow_empty=True, secret=True) or None
    tel = _ask_update("Contact", user.tel, validator.validate_tel)
    print(user_service.update_user(sid, name=name, password=password, tel=tel)[1])


def _delete_user():
    sid = ask("Student ID to delete: ", validator.validate_student_id)
    if sid == _current_id():
        print("You cannot delete the account you are logged in with.")
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        return
    if not confirm(f"Delete user '{user.name}' ({sid})? Their history will be removed"):
        print("Deletion cancelled.")
        return
    print(user_service.delete_user(sid)[1])


def _change_permission():
    sid = ask("Student ID: ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        return
    if sid == _current_id():
        print("You cannot change your own permission level.")
        return
    make_admin = confirm(f"Make '{sid}' an administrator? (answer n to make a regular user)")
    print(user_service.set_admin(sid, make_admin)[1])


def circulation_menu():
    items = [
        MenuItem("1", "l", "List active loans", _list_loans),
        MenuItem("2", "o", "List overdue loans", _list_overdue),
        MenuItem("3", "r", "Return a book on behalf of a user", _return_for_user),
        MenuItem("4", "v", "View reservation queues", _list_reservations),
    ]
    run_menu("Circulation Management", items, MAIN_HELP)


def _list_loans():
    print_rows(borrow_service.get_all_active_loans(), LOAN_COLUMNS)


def _list_overdue():
    print_rows(borrow_service.get_overdue_loans(), LOAN_COLUMNS)


def _return_for_user():
    sid = ask("Borrower's student ID: ", validator.validate_student_id)
    bid = ask("Book ID: ", validator.validate_book_id)
    print(borrow_service.return_book(sid, bid)[1])


def _list_reservations():
    print_rows(borrow_service.get_all_reservations(),
               [("BookId", "Book ID"), ("BookName", "Title"), ("Position", "Queue No."),
                ("StudentId", "Student ID"), ("Name", "Name")])


def statistics_menu():
    items = [
        MenuItem("1", "o", "System overview", _overview),
        MenuItem("2", "s", "Books with insufficient stock", _insufficient_stock),
        MenuItem("3", "c", "Circulation frequency ranking", _circulation_frequency),
        MenuItem("4", "g", "Generate statistical charts (PNG)", _generate_charts),
    ]
    run_menu("System Statistics", items, MAIN_HELP)


def _overview():
    stats = stats_service.get_overview()
    print(f"Total books       : {stats['total_books']}")
    print(f"Total users       : {stats['total_users']}")
    print(f"Current loans     : {stats['active_loans']}")
    print(f"Overdue loans     : {stats['overdue_loans']}")
    print(f"Reservations      : {stats['reservations']}")
    print(f"Low-stock titles  : {len(stats['insufficient_stock'])}")


def _insufficient_stock():
    print_rows(stats_service.get_insufficient_stock(),
               [("BookId", "Book ID"), ("BookName", "Title"), ("NumStorage", "Stock")])


def _circulation_frequency():
    print_rows(stats_service.get_circulation_frequency(),
               [("BookId", "Book ID"), ("BookName", "Title"), ("Times", "Times borrowed")])


def _generate_charts():
    paths = chart_generator.generate_all_charts()
    if not paths:
        print("No chart could be generated (no data or matplotlib unavailable).")
        return
    for path in paths:
        print(f"Saved: {path}")
    removed = chart_generator.delete_old_charts()
    if removed:
        print(f"Removed {removed} outdated chart file(s).")


def data_menu():
    items = [
        MenuItem("1", "u", "Export user data (CSV/JSON)", _export_users),
        MenuItem("2", "k", "Export book data (CSV/JSON)", _export_books),
        MenuItem("3", "i", "Import users (CSV/JSON)", _import_users),
        MenuItem("4", "m", "Import books (CSV/JSON)", _import_books),
    ]
    run_menu("Data Import / Export", items, MAIN_HELP)


def _export_users():
    print(data_io.export_users(_export_name_path("users.csv"))[1])


def _export_books():
    print(data_io.export_books(_export_name_path("books.json"))[1])


def _import_users():
    path = ask("Path of the user file (.csv/.json): ", _validate_file_name)
    print(data_io.import_users(path)[1])


def _import_books():
    path = ask("Path of the book file (.csv/.json): ", _validate_file_name)
    print(data_io.import_books(path)[1])


def backup_menu():
    items = [
        MenuItem("1", "c", "Create a backup now", _create_backup),
        MenuItem("2", "l", "List backup files", _list_backups),
        MenuItem("3", "r", "Restore from a backup file", _restore_backup),
        MenuItem("4", "s", "Periodic backup status", _backup_status),
    ]
    run_menu("Backup and Recovery", items, MAIN_HELP)


def _create_backup():
    path = backup_manager.create_backup()
    print(f"Backup created: {path}" if path else "Backup failed. See logs/system.log.")


def _list_backups():
    backups = backup_manager.list_backups()
    print_rows([{"File": os.path.basename(p)} for p in backups], [("File", "Backup file")])


def _restore_backup():
    _list_backups()
    raw = ask("Backup file (name in data/backup or full path): ", _nonempty)
    path = raw if os.path.isabs(raw) or os.path.dirname(raw) else os.path.join(
        FILE_PATHS["backup_dir"], raw)
    if not confirm("Restoring replaces the current database. Continue"):
        print("Restore cancelled.")
        return
    if backup_manager.restore_backup(path):
        print("Restore completed successfully.")
    else:
        print("Restore failed. Check the file and see logs/system.log.")


def _backup_status():
    state = "running" if backup_manager.is_periodic_running() else "stopped"
    print(f"Periodic automatic backup is {state}.")
