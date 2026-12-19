"""Multi-level command-line menus (main -> role menu -> sub-menu) with shortcut keys."""
import os

from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui.console import (InputAborted, ask, ask_password, confirm, pause, print_table,
                        print_title, prompt, show_result)
from utils.database import BusinessError, DatabaseError, db_manager, get_table_structure
from utils.logger import log_error
from utils.validators import validator

EXIT = "exit"
BACK = "back"
BACK_KEYS = ("0", "q")

BOOK_COLUMNS = [("book_id", "Book ID"), ("title", "Title"), ("author", "Author"),
                ("category", "Category"), ("publisher", "Publisher"),
                ("publish_time", "Pub. date"), ("storage", "Stock"),
                ("available", "Available"), ("reserved", "Reserved")]
USER_COLUMNS = [("student_id", "Student ID"), ("name", "Name"), ("role", "Role"),
                ("tel", "Contact"), ("created", "Created")]


def _safe(handler):
    """Run a menu action; convert all failures into friendly messages."""
    try:
        return handler()
    except InputAborted:
        raise
    except (BusinessError, DatabaseError) as exc:
        print(f"Error: {exc}")
    except Exception as exc:  # the program must keep running
        log_error("MENU", f"{getattr(handler, '__name__', 'action')}: {exc!r}")
        print("An unexpected error occurred. The operation was cancelled; the system is still running.")
    return None


def run_menu(title, options, back_label="Back"):
    """Generic menu loop. options: list of (shortcut, label, handler)."""
    while True:
        print_title(title)
        for number, (shortcut, label, _) in enumerate(options, start=1):
            print(f"  {number}. {label}  [{shortcut}]")
        print(f"  0. {back_label}  [q]")
        print("  h. Help (input formats, functions, shortcut keys)  [h]")
        choice = prompt("Select an option: ").lower()
        if choice in BACK_KEYS:
            return BACK
        if choice == "h":
            show_help()
            continue
        handled = False
        for number, (shortcut, _, handler) in enumerate(options, start=1):
            if choice in (str(number), shortcut):
                handled = True
                result = _safe(handler)
                if result == EXIT:
                    return EXIT
                break
        if not handled and choice:
            print("Invalid option. Use a number or the shortcut key shown in the menu.")


def show_help():
    print_title("HELP")
    print("1. INPUT FORMAT INSTRUCTIONS")
    print("   Student ID : 1-20 letters or digits, no spaces or special characters.")
    print("   Password   : 6-40 characters (hidden while typing).")
    print("   Name       : 1-20 characters, Chinese or English letters.")
    print("   Contact    : phone number (digits, +, -, spaces) or email, up to 30 characters.")
    print("   Book ID    : 1-30 letters, digits or hyphens (ISBN recommended).")
    print("   Title/Author/Publisher/Category: text within the length limits shown in prompts.")
    print("   Dates      : YYYY-MM-DD, e.g. 2024-03-15 (real calendar dates only).")
    print("   Quantities : non-negative whole numbers.")
    print("   Type /back at any prompt to cancel the current operation.\n")
    print("2. FUNCTION DESCRIPTIONS")
    print("   Borrow    : up to 5 books (regular users) or 10 (administrators); at most 2 copies of one title.")
    print("   Return    : returns one borrowed copy and notifies the next reader in the queue.")
    print("   Reserve   : joins the waiting queue when a book is out of stock (queue number shown).")
    print("   Records   : shows currently borrowed items (with due dates), reservations and history.")
    print("   Search    : fuzzy title search and exact author/category/ID/publisher search, combinable.")
    print("   Admin     : user and book CRUD, role changes, circulation lists, statistics and charts,")
    print("               JSON/CSV import and export, database backup and restore.")
    print("   Loan period: 30 days. Books with stock below 5 are listed as low stock.\n")
    print("3. SHORTCUT KEYS")
    print("   Enter the number or the letter in brackets to choose an option.")
    print("   0 or q : go back / logout / exit.   h : show this help.")
    pause()


# ----- main menu and authentication ----------------------------------------
def main_menu():
    options = [
        ("l", "User login", login_flow),
        ("r", "User registration", register_flow),
        ("i", "System information", show_system_info),
        ("x", "Exit system", lambda: EXIT),
    ]
    return run_menu("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", options, back_label="Exit system")


def login_flow():
    print_title("USER LOGIN")
    student_id = ask("Student ID", validator.validate_student_id)
    if student_id is None:
        return None
    password = ask_password("Password")
    if password is None:
        return None
    ok, message = auth_service.login(student_id, password)
    show_result(ok, message)
    if not ok:
        pause()
        return None
    try:
        if auth_service.is_admin():
            run_menu("ADMINISTRATOR MENU", admin_options(), back_label="Logout")
        else:
            run_menu("USER MENU", user_options(), back_label="Logout")
    finally:
        auth_service.logout()
        print("You have been logged out.")
    return None


def register_flow():
    print_title("USER REGISTRATION")
    student_id = ask("Student ID (letters/digits, max 20)", validator.validate_student_id)
    if student_id is None:
        return None
    name = ask("Name (max 20 characters)", validator.validate_name)
    if name is None:
        return None
    password = ask_password("Password (6-40 characters)", validator.validate_password)
    if password is None:
        return None
    confirmation = ask_password("Confirm password")
    if confirmation is None:
        return None
    if confirmation != password:
        show_result(False, "Passwords do not match.")
        return None
    tel = ask("Contact (phone or email, optional, Enter to skip)", validator.validate_tel, allow_empty=True)
    if tel is None:
        return None
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    show_result(ok, message)
    return None


def show_system_info():
    print_title("SYSTEM INFORMATION")
    print(f"Database mode : {db_mode_manager.mode}")
    print(f"Database file : {db_manager.db_path}")
    connected = db_manager.test_connection()
    print(f"Connection    : {'OK' if connected else 'FAILED - check the database file and permissions'}")
    for table in ("user", "book", "user_book"):
        print(f"\nTable '{table}' structure:")
        print_table(get_table_structure(table),
                    [("name", "Column"), ("type", "Type"), ("notnull", "NotNull"), ("pk", "PrimaryKey")])
    print(f"\nLog directory : {FILE_PATHS['log_dir']}")
    print(f"Charts        : {FILE_PATHS['charts_dir']}")
    print(f"Backups       : {FILE_PATHS['backup_dir']}")
    pause()
    return None


# ----- role menus ------------------------------------------------------------
def user_options():
    return [
        ("b", "Borrow a book", borrow_flow),
        ("r", "Return a book", return_flow),
        ("v", "Reserve a book (join waiting queue)", reserve_flow),
        ("c", "Cancel a reservation", cancel_reservation_flow),
        ("m", "My circulation records", my_records_flow),
        ("s", "Search books", search_flow),
        ("t", "Book status", book_status_flow),
    ]


def user_menu():
    return run_menu("USER MENU", user_options(), back_label="Back")


def admin_options():
    return [
        ("u", "User management", user_management_menu),
        ("k", "Book management", book_management_menu),
        ("c", "Circulation management", circulation_menu),
        ("s", "System statistics and charts", statistics_menu),
        ("d", "Data import/export and backup", data_menu),
        ("f", "Regular user functions", user_menu),
    ]


def _operator():
    return auth_service.current_student_id()


def _ask_student_id(label="Student ID"):
    """Ask for a student ID. Logged-in users may press Enter for themselves;
    regular users cannot operate on other accounts."""
    current = auth_service.current_user
    if current is not None:
        label = f"{label} (Enter = {current.studentId})"
    value = ask(label, validator.validate_student_id, allow_empty=current is not None)
    if value is None:
        return None
    if value == "":
        return current.studentId
    if current is not None and not auth_service.is_admin() and value != current.studentId:
        show_result(False, "Regular users can only operate on their own account.")
        return None
    return value


# ----- circulation -----------------------------------------------------------
def borrow_flow():
    print_title("BORROW A BOOK")
    student_id = _ask_student_id()
    if student_id is None:
        return None
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return None
    ok, message = borrow_service.borrow_book(student_id, book_id)
    show_result(ok, message)
    return None


def return_flow():
    print_title("RETURN A BOOK")
    student_id = _ask_student_id()
    if student_id is None:
        return None
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return None
    ok, message = borrow_service.return_book(student_id, book_id)
    show_result(ok, message)
    return None


def reserve_flow():
    print_title("RESERVE A BOOK")
    student_id = _ask_student_id()
    if student_id is None:
        return None
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return None
    ok, message = borrow_service.reserve_book(student_id, book_id)
    show_result(ok, message)
    return None


def cancel_reservation_flow():
    print_title("CANCEL A RESERVATION")
    student_id = _ask_student_id()
    if student_id is None:
        return None
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return None
    ok, message = borrow_service.cancel_reservation(student_id, book_id)
    show_result(ok, message)
    return None


def my_records_flow():
    student_id = _ask_student_id()
    if student_id is None:
        return None
    records = borrow_service.get_user_records(student_id)
    print_title(f"CIRCULATION RECORDS - {student_id}")
    print("\n[Currently borrowed]")
    print_table(records["borrowed"], [("book_id", "Book ID"), ("title", "Title"),
                                      ("borrow_time", "Borrowed"), ("due_date", "Due"),
                                      ("overdue", "Overdue")])
    print("\n[Reservation queue]")
    print_table(records["reservations"], [("book_id", "Book ID"), ("title", "Title"),
                                          ("borrow_time", "Reserved on"),
                                          ("queue_position", "Queue No.")])
    print("\n[History]")
    print_table(records["history"], [("book_id", "Book ID"), ("title", "Title"),
                                     ("borrow_time", "Borrowed"), ("return_time", "Returned")])
    pause()
    return None


def circulation_menu():
    return run_menu("CIRCULATION MANAGEMENT", [
        ("l", "List active loans", list_active_loans),
        ("o", "List overdue loans", list_overdue_loans),
        ("b", "Borrow a book for a user", borrow_flow),
        ("r", "Return a book for a user", return_flow),
        ("v", "Reserve a book for a user", reserve_flow),
        ("c", "Cancel a user's reservation", cancel_reservation_flow),
    ], back_label="Back to admin menu")


LOAN_COLUMNS = [("student_id", "Student ID"), ("book_id", "Book ID"), ("title", "Title"),
                ("borrow_time", "Borrowed"), ("due_date", "Due"), ("overdue", "Overdue")]


def list_active_loans():
    print_table(borrow_service.get_active_loans(), LOAN_COLUMNS)
    pause()
    return None


def list_overdue_loans():
    print_table(borrow_service.get_overdue_loans(), LOAN_COLUMNS)
    pause()
    return None


# ----- user management -------------------------------------------------------
def user_management_menu():
    return run_menu("USER MANAGEMENT", [
        ("l", "List all users", list_users),
        ("v", "View user details", view_user),
        ("a", "Register a new user", register_flow),
        ("e", "Update user information", update_user_flow),
        ("d", "Delete a user", delete_user_flow),
        ("p", "Change user role (permissions)", set_role_flow),
    ], back_label="Back to admin menu")


def _user_rows(users):
    return [{"student_id": u.studentId, "name": u.name, "role": u.role_name,
             "tel": u.tel or "", "created": u.createTime or ""} for u in users]


def list_users():
    print_table(_user_rows(user_service.get_all_users()), USER_COLUMNS)
    pause()
    return None


def view_user():
    student_id = ask("Student ID", validator.validate_student_id)
    if student_id is None:
        return None
    user = user_service.get_user_by_id(student_id)
    if user is None:
        show_result(False, "User not found.")
        return None
    print(f"Student ID : {user.studentId}")
    print(f"Name       : {user.name}")
    print(f"Role       : {user.role_name}")
    print(f"Contact    : {user.tel or '-'}")
    print(f"Created    : {user.createTime or '-'}")
    print(f"Updated    : {user.updateTime or '-'}")
    pause()
    return None


def update_user_flow():
    print_title("UPDATE USER")
    student_id = ask("Student ID of the user", validator.validate_student_id)
    if student_id is None:
        return None
    if user_service.get_user_by_id(student_id) is None:
        show_result(False, "User not found.")
        return None
    name = ask("New name (optional, Enter to skip)", validator.validate_name, allow_empty=True)
    if name is None:
        return None
    password = ask_password("New password (optional, Enter to skip)", validator.validate_password,
                            allow_empty=True)
    if password is None:
        return None
    tel = ask("New contact (optional, Enter to skip)", validator.validate_tel, allow_empty=True)
    if tel is None:
        return None
    ok, message = user_service.update_user(student_id, name=name or None, password=password or None,
                                           tel=tel or None, operator=_operator())
    show_result(ok, message)
    return None


def delete_user_flow():
    print_title("DELETE USER")
    student_id = ask("Student ID of the user to delete", validator.validate_student_id)
    if student_id is None:
        return None
    if not confirm(f"Permanently delete user {student_id} and their history? This cannot be undone"):
        show_result(False, "Deletion cancelled.")
        return None
    ok, message = user_service.delete_user(student_id, operator=_operator())
    show_result(ok, message)
    return None


def set_role_flow():
    print_title("CHANGE USER ROLE")
    student_id = ask("Student ID of the user", validator.validate_student_id)
    if student_id is None:
        return None
    print("  1. Regular user\n  2. Administrator")
    choice = ask("Choose role (1 or 2)", lambda v: (v in ("1", "2"), "Please enter 1 or 2."))
    if choice is None:
        return None
    is_admin = choice == "2"
    if not confirm(f"Set {student_id} to {'administrator' if is_admin else 'regular user'}"):
        show_result(False, "Change cancelled.")
        return None
    ok, message = user_service.set_admin_flag(student_id, is_admin, operator=_operator())
    show_result(ok, message)
    return None


# ----- book management -------------------------------------------------------
def book_management_menu():
    return run_menu("BOOK MANAGEMENT", [
        ("l", "List all books", list_books),
        ("s", "Search books", search_flow),
        ("a", "Add a book", add_book_flow),
        ("u", "Update book information", update_book_flow),
        ("d", "Delete a book", delete_book_flow),
        ("t", "Book status and circulation", book_status_flow),
    ], back_label="Back to admin menu")


def _book_rows(books):
    return [{"book_id": b.bookId, "title": b.bookName, "author": b.author,
             "category": b.category or "", "publisher": b.publisher or "",
             "publish_time": b.publishTime or "", "storage": b.numStorage,
             "available": b.numCanBorrow, "reserved": b.numBookinged} for b in books]


def list_books():
    print_table(_book_rows(book_service.get_all_books()), BOOK_COLUMNS)
    pause()
    return None


def search_flow():
    print_title("SEARCH BOOKS")
    print("Fill in one or more conditions; press Enter to skip a condition. Title search is fuzzy.")
    title = ask("Title keyword", allow_empty=True)
    if title is None:
        return None
    author = ask("Author (exact)", allow_empty=True)
    if author is None:
        return None
    category = ask("Category (exact)", allow_empty=True)
    if category is None:
        return None
    book_id = ask("Book ID (exact)", allow_empty=True)
    if book_id is None:
        return None
    publisher = ask("Publisher (exact)", allow_empty=True)
    if publisher is None:
        return None
    if not any([title, author, category, book_id, publisher]):
        show_result(False, "Please enter at least one search condition.")
        return None
    results = book_service.search_books(title=title or None, author=author or None,
                                        category=category or None, book_id=book_id or None,
                                        publisher=publisher or None)
    print(f"{len(results)} book(s) found.")
    print_table(_book_rows(results), BOOK_COLUMNS)
    pause()
    return None


def _book_specs():
    return [
        ("title", "Title (1-30 characters)", validator.validate_book_title, False),
        ("book_id", "Book ID (ISBN recommended, 1-30 characters)", validator.validate_book_id, False),
        ("author", "Author (1-20 characters)", validator.validate_author, False),
        ("category", "Category (optional, max 10 characters)", validator.validate_category, True),
        ("publisher", "Publisher (optional, max 30 characters)", validator.validate_publisher, True),
        ("publish_time", "Publication date YYYY-MM-DD (optional)", validator.validate_optional_date, True),
        ("stock", "Stock quantity (non-negative integer)", validator.validate_non_negative_int, False),
    ]


def add_book_flow():
    print_title("ADD A BOOK")
    values = {}
    for key, label, rule, optional in _book_specs():
        value = ask(label, rule, allow_empty=optional)
        if value is None:
            return None
        values[key] = value
    ok, message = book_service.add_book(
        values["title"], values["book_id"], values["author"],
        values["category"] or None, values["publisher"] or None,
        values["publish_time"] or None, int(values["stock"]))
    show_result(ok, message)
    return None


def update_book_flow():
    print_title("UPDATE BOOK")
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return None
    book = book_service.get_book_by_id(book_id)
    if book is None:
        show_result(False, "Book not found.")
        return None
    print(f"Current: '{book.bookName}' by {book.author}, stock {book.numStorage}, "
          f"available {book.numCanBorrow}, reserved {book.numBookinged}")
    changes = {}
    updatable = [
        ("book_name", "New title", validator.validate_book_title),
        ("author", "New author", validator.validate_author),
        ("category", "New category", validator.validate_category),
        ("publisher", "New publisher", validator.validate_publisher),
        ("publish_time", "New publication date (YYYY-MM-DD)", validator.validate_optional_date),
        ("num_storage", "New stock quantity", validator.validate_non_negative_int),
    ]
    for key, label, rule in updatable:
        value = ask(f"{label} (optional, Enter to skip)", rule, allow_empty=True)
        if value is None:
            return None
        if value != "":
            changes[key] = value
    if not changes:
        show_result(False, "No changes were provided.")
        return None
    ok, message = book_service.update_book(book_id, **changes)
    show_result(ok, message)
    return None


def delete_book_flow():
    print_title("DELETE BOOK")
    book_id = ask("Book ID to delete", validator.validate_book_id)
    if book_id is None:
        return None
    if not confirm(f"Permanently delete book {book_id}? This cannot be undone"):
        show_result(False, "Deletion cancelled.")
        return None
    ok, message = book_service.delete_book(book_id)
    show_result(ok, message)
    return None


def book_status_flow():
    print_title("BOOK STATUS")
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return None
    book = book_service.get_book_by_id(book_id)
    if book is None:
        show_result(False, "Book not found.")
        pause()
        return None
    print(f"Title      : {book.bookName}")
    print(f"Book ID    : {book.bookId}")
    print(f"Author     : {book.author}")
    print(f"Category   : {book.category or '-'}")
    print(f"Publisher  : {book.publisher or '-'}")
    print(f"Pub. date  : {book.publishTime or '-'}")
    print(f"Stock      : {book.numStorage}")
    print(f"Available  : {book.numCanBorrow}")
    print(f"Reserved   : {book.numBookinged}")
    rows = []
    for record in borrow_service.get_book_circulation(book.bookId):
        if record.borrowState:
            status = "Borrowed"
        elif record.bookingState > 0:
            status = f"Reserved (queue {record.bookingState})"
        else:
            status = "Returned"
        rows.append({"student_id": record.studentId, "status": status,
                     "borrow_time": record.borrowTime or "", "return_time": record.returnTime or ""})
    print("\nCirculation records:")
    print_table(rows, [("student_id", "Student ID"), ("status", "Status"),
                       ("borrow_time", "Borrowed"), ("return_time", "Returned")])
    pause()
    return None


# ----- statistics ------------------------------------------------------------
def statistics_menu():
    return run_menu("SYSTEM STATISTICS", [
        ("s", "Summary (books, users, loans, reservations)", show_summary),
        ("w", f"Low-stock books (stock below {LOW_STOCK_THRESHOLD})", show_low_stock),
        ("f", "Circulation frequency ranking", show_frequency),
        ("c", "Generate statistical charts (PNG)", generate_charts),
    ], back_label="Back to admin menu")


def show_summary():
    summary = stats_service.get_summary()
    print_title("SYSTEM SUMMARY")
    print(f"Total books          : {summary['total_books']}")
    print(f"Total users          : {summary['total_users']}")
    print(f"Current loans        : {summary['active_loans']}")
    print(f"Current reservations : {summary['active_reservations']}")
    print("\nInsufficient stock:")
    print_table(summary["low_stock"], [("title", "Title"), ("book_id", "Book ID"), ("stock", "Stock")])
    pause()
    return None


def show_low_stock():
    rows = [{"title": b.bookName, "book_id": b.bookId, "stock": b.numStorage}
            for b in book_service.get_low_stock_books()]
    print_table(rows, [("title", "Title"), ("book_id", "Book ID"), ("stock", "Stock")])
    pause()
    return None


def show_frequency():
    rows = []
    for rank, row in enumerate(stats_service.get_circulation_frequency(), start=1):
        rows.append({"rank": rank, "book_id": row["book_id"], "title": row["title"],
                     "times": row["times"]})
    print_table(rows, [("rank", "Rank"), ("book_id", "Book ID"), ("title", "Title"),
                       ("times", "Circulations")])
    pause()
    return None


def generate_charts():
    paths = stats_service.generate_charts()
    if not paths:
        show_result(False, "No chart data available or chart generation failed. See logs.")
    for path in paths:
        show_result(True, f"Chart saved: {path}")
    pause()
    return None


# ----- data import/export and backup -----------------------------------------
def data_menu():
    return run_menu("DATA IMPORT/EXPORT AND BACKUP", [
        ("u", "Export user data to CSV", export_users),
        ("b", "Export book data to JSON", export_books_json),
        ("k", "Export book data to CSV", export_books_csv),
        ("i", "Import users (JSON or CSV)", import_users),
        ("m", "Import books (JSON or CSV)", import_books),
        ("p", "Back up database now", backup_now),
        ("r", "Restore database from backup", restore_backup),
    ], back_label="Back to admin menu")


def _report_export(path):
    if path:
        show_result(True, f"Exported to {path}")
    else:
        show_result(False, "Export failed. See logs/system.log for details.")
    pause()


def export_users():
    _report_export(data_io_service.export_users_csv())
    return None


def export_books_json():
    _report_export(data_io_service.export_books_json())
    return None


def export_books_csv():
    _report_export(data_io_service.export_books_csv())
    return None


def import_users():
    path = ask("Path to a user data file (.json or .csv)")
    if path is None:
        return None
    ok, message = data_io_service.import_users(path)
    show_result(ok, message)
    return None


def import_books():
    path = ask("Path to a book data file (.json or .csv)")
    if path is None:
        return None
    ok, message = data_io_service.import_books(path)
    show_result(ok, message)
    return None


def backup_now():
    path = backup_service.backup_database()
    if path:
        show_result(True, f"Backup created: {path}")
    else:
        show_result(False, "Backup failed. See logs/system.log for details.")
    pause()
    return None


def restore_backup():
    backups = backup_service.list_backups()
    if not backups:
        show_result(False, f"No backup files found in {FILE_PATHS['backup_dir']}.")
        pause()
        return None
    for number, path in enumerate(backups, start=1):
        print(f"  {number}. {os.path.basename(path)}")
    choice = ask("Backup number to restore")
    if choice is None:
        return None
    if not choice.isdigit() or not 1 <= int(choice) <= len(backups):
        show_result(False, "Invalid backup number.")
        return None
    if not confirm("Restoring replaces the current database (a safety backup is made first). Continue"):
        show_result(False, "Restore cancelled.")
        return None
    ok = backup_service.restore_database(backups[int(choice) - 1])
    show_result(ok, "Database restored successfully." if ok else "Restore failed. See logs/system.log.")
    return None
