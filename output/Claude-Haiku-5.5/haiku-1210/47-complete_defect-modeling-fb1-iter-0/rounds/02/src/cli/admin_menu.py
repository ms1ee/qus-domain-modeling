"""Administrator menus: users, books, circulation, statistics, data, backup and system log."""
from collections import deque

from cli.console import (
    BOOK_COLUMNS,
    FREQUENCY_COLUMNS,
    LOAN_COLUMNS,
    LOW_STOCK_COLUMNS,
    QUEUE_COLUMNS,
    USER_COLUMNS,
    MenuItem,
    confirm,
    pause,
    print_rows,
    prompt,
    prompt_new_password,
    run_menu,
    to_rows,
)
from cli.user_menu import (
    book_status_flow,
    borrow_flow,
    return_flow,
    search_books_flow,
    user_menu,
)
from config.settings import FILE_PATHS, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.statistics_service import statistics_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.validators import validator


def _require_admin():
    if not auth_service.is_admin():
        print("  Access denied: administrator privileges are required.")
        return False
    return True


def _operator_id():
    return auth_service.current_student_id()


# ----- user management -------------------------------------------------------
def list_users_action():
    users = user_service.get_all_users()
    print(f"\n  {len(users)} user(s):")
    print_rows(to_rows(users), USER_COLUMNS)
    pause()


def view_user_action():
    sid = prompt("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
        pause()
        return
    print(f"\n  Student ID : {user.studentId}")
    print(f"  Name       : {user.name}")
    print(f"  Role       : {user.role}")
    print(f"  Contact    : {user.tel or '-'}")
    print(f"  Created    : {user.createTime}")
    loans = borrow_service.get_user_circulation(sid)
    print(f"  Active loans: {len(loans['borrowed'])}, reservations: {len(loans['reserved'])}, "
          f"returned records: {len(loans['history'])}")
    pause()


def add_user_action():
    print("\n--- Add user account ---")
    sid = prompt("Student ID", validator.validate_student_id)
    name = prompt("Name", validator.validate_name)
    password = prompt_new_password()
    tel = prompt("Contact (optional)", validator.validate_contact, allow_empty=True)
    ok, message = user_service.register_user(sid, name, password, tel or None)
    print(f"  {message}")
    if ok and confirm("Grant administrator privileges to this account?"):
        _, message = user_service.set_permission(sid, True, _operator_id())
        print(f"  {message}")
    pause()


def update_user_action():
    sid = prompt("Student ID of the user to update", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
        pause()
        return
    print(f"  Current name: {user.name}   contact: {user.tel or '-'}")
    name = prompt("New name (Enter to keep)", validator.validate_name, allow_empty=True) or None
    password = prompt_new_password() if confirm("Change the password?") else None
    tel = prompt("New contact (Enter to keep)", validator.validate_contact, allow_empty=True) or None
    if name is None and password is None and tel is None:
        print("  No changes were made.")
        pause()
        return
    ok, message = user_service.update_user(sid, name=name, password=password, tel=tel)
    print(f"  {message}")
    pause()


def delete_user_action():
    sid = prompt("Student ID of the user to delete", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
        pause()
        return
    print(f"  User: {user.name} ({user.role})")
    if not confirm(f"Permanently delete user '{sid}'?"):
        print("  Deletion cancelled.")
        pause()
        return
    ok, message = user_service.delete_user(sid, operator_id=_operator_id())
    print(f"  {message}")
    pause()


def set_permission_action():
    sid = prompt("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
        pause()
        return
    print(f"  Current role: {user.role}")
    make_admin = confirm("Grant Administrator role? (y = Administrator, n = Regular User)")
    ok, message = user_service.set_permission(sid, make_admin, _operator_id())
    print(f"  {message}")
    pause()


def user_management_menu():
    if not _require_admin():
        return None
    items = [
        MenuItem("1", "l", "List all users", list_users_action),
        MenuItem("2", "a", "Add user account", add_user_action),
        MenuItem("3", "v", "View user details", view_user_action),
        MenuItem("4", "u", "Update user", update_user_action),
        MenuItem("5", "d", "Delete user (confirmation required)", delete_user_action),
        MenuItem("6", "p", "Change user permission", set_permission_action),
    ]
    return run_menu("USER MANAGEMENT", items, back_label="Back")


# ----- book management -------------------------------------------------------
def list_books_action():
    books = book_service.get_all_books()
    print(f"\n  {len(books)} book(s):")
    print_rows(to_rows(books), BOOK_COLUMNS)
    pause()


def add_book_action():
    print("\n--- Add a new book ---")
    book_name = prompt("Title (1-30 characters)", validator.validate_book_name)
    book_id = prompt("Book ID (ISBN recommended, 1-30 characters)", validator.validate_book_id)
    author = prompt("Author (1-20 characters)", validator.validate_author)
    category = prompt("Category (optional, max 10)", validator.validate_category, allow_empty=True)
    publisher = prompt("Publisher (optional, max 30)", validator.validate_publisher, allow_empty=True)
    publish_time = prompt("Publication date (optional, YYYY-MM-DD)",
                          validator.validate_optional_date, allow_empty=True)
    stock_text = prompt(
        "Stock quantity (whole number, Enter for 0)",
        lambda v: validator.validate_non_negative_int(v, "Stock quantity"),
        allow_empty=True,
    )
    stock = int(stock_text) if stock_text else 0
    ok, message = book_service.add_book(book_name, book_id, author, category or None,
                                        publisher or None, publish_time or None, stock)
    print(f"  {message}")
    pause()


def update_book_action():
    bid = prompt("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  Book not found.")
        pause()
        return
    print(f"  Current: title={book.bookName} | author={book.author} | category={book.category or '-'} | "
          f"publisher={book.publisher or '-'} | date={book.publishTime or '-'} | stock={book.numStorage}")
    changes = {}
    value = prompt("New title (Enter to keep)", validator.validate_book_name, allow_empty=True)
    if value:
        changes["book_name"] = value
    value = prompt("New author (Enter to keep)", validator.validate_author, allow_empty=True)
    if value:
        changes["auth"] = value
    value = prompt("New category (Enter to keep)", validator.validate_category, allow_empty=True)
    if value:
        changes["category"] = value
    value = prompt("New publisher (Enter to keep)", validator.validate_publisher, allow_empty=True)
    if value:
        changes["publisher"] = value
    value = prompt("New publication date (Enter to keep)", validator.validate_optional_date,
                   allow_empty=True)
    if value:
        changes["publish_time"] = value
    value = prompt("New stock quantity (Enter to keep)",
                   lambda v: validator.validate_non_negative_int(v, "Stock quantity"),
                   allow_empty=True)
    if value:
        changes["num_storage"] = int(value)
    if not changes:
        print("  No changes were made.")
        pause()
        return
    ok, message = book_service.update_book(bid, **changes)
    print(f"  {message}")
    pause()


def delete_book_action():
    bid = prompt("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  Book not found.")
        pause()
        return
    print(f"  Book: {book.bookName} (stock {book.numStorage})")
    if not confirm(f"Permanently delete book '{bid}'? Its circulation records will be removed"):
        print("  Deletion cancelled.")
        pause()
        return
    ok, message = book_service.delete_book(bid)
    print(f"  {message}")
    pause()


def book_management_menu():
    if not _require_admin():
        return None
    items = [
        MenuItem("1", "a", "Add a book", add_book_action),
        MenuItem("2", "u", "Update book information", update_book_action),
        MenuItem("3", "d", "Delete a book (confirmation required)", delete_book_action),
        MenuItem("4", "s", "Search books", search_books_flow),
        MenuItem("5", "l", "List all books", list_books_action),
        MenuItem("6", "v", "Book details & circulation status", lambda: book_status_flow(True)),
    ]
    return run_menu("BOOK MANAGEMENT", items, back_label="Back")


# ----- circulation management ------------------------------------------------
def active_loans_action():
    loans = borrow_service.get_active_loans()
    print(f"\n  {len(loans)} active loan(s):")
    print_rows(loans, LOAN_COLUMNS)
    pause()


def borrow_on_behalf_action():
    sid = prompt("Student ID", validator.validate_student_id)
    borrow_flow(sid)


def return_on_behalf_action():
    sid = prompt("Student ID", validator.validate_student_id)
    return_flow(sid)


def reservation_queue_action():
    bid = prompt("Book ID", validator.validate_book_id)
    queue = borrow_service.get_reservation_queue(bid)
    print(f"\n  Reservation queue for {bid}:")
    print_rows(queue, QUEUE_COLUMNS)
    pause()


def circulation_management_menu():
    if not _require_admin():
        return None
    items = [
        MenuItem("1", "a", "View all active loans", active_loans_action),
        MenuItem("2", "b", "Borrow on behalf of a student", borrow_on_behalf_action),
        MenuItem("3", "r", "Return on behalf of a student", return_on_behalf_action),
        MenuItem("4", "q", "View reservation queue of a book", reservation_queue_action),
    ]
    return run_menu("CIRCULATION MANAGEMENT", items, back_label="Back")


# ----- statistics ------------------------------------------------------------
def summary_action():
    summary = statistics_service.get_summary()
    if not summary:
        print("  Statistics are unavailable (database error).")
        pause()
        return
    print(f"\n  Total books      : {summary['total_books']}")
    print(f"  Total users      : {summary['total_users']}")
    print(f"  Current loans    : {summary['active_loans']}")
    print(f"  Reservations     : {summary['reservations']}")
    print(f"  Total copies     : {summary['total_copies']}")
    print(f"  Available copies : {summary['available_copies']}")
    low = statistics_service.get_low_stock_books(LOW_STOCK_THRESHOLD)
    print(f"\n  Books with insufficient stock (fewer than {LOW_STOCK_THRESHOLD} copies): {len(low)}")
    print_rows(low, LOW_STOCK_COLUMNS)
    frequency = statistics_service.get_circulation_frequency()
    print("\n  Circulation frequency (most borrowed first):")
    print_rows(frequency, FREQUENCY_COLUMNS)
    pause()


def charts_action():
    paths = statistics_service.generate_charts()
    if paths:
        for path in paths:
            print(f"  Saved: {path}")
    else:
        print("  No charts were generated (no data or a rendering error).")
    pause()


def cleanup_charts_action():
    removed = chart_generator.clean_old_charts()
    print(f"  Removed {removed} outdated chart file(s).")
    pause()


def statistics_menu():
    if not _require_admin():
        return None
    items = [
        MenuItem("1", "s", "System summary & frequency statistics", summary_action),
        MenuItem("2", "c", "Generate statistical charts (PNG)", charts_action),
        MenuItem("3", "o", "Remove outdated chart files", cleanup_charts_action),
    ]
    return run_menu("SYSTEM STATISTICS", items, back_label="Back")


# ----- data import / export --------------------------------------------------
def _clean_path(text):
    return text.strip().strip('"').strip("'")


def export_users_action():
    ok, message = data_io_service.export_users_csv()
    print(f"  {message}")
    pause()


def export_books_action():
    ok, message = data_io_service.export_books_json()
    print(f"  {message}")
    pause()


def import_books_action():
    path = _clean_path(prompt("Path to a .json or .csv book file"))
    ok, message = data_io_service.import_books(path)
    print(f"  {message}")
    pause()


def import_users_action():
    path = _clean_path(prompt("Path to a .json or .csv user file"))
    ok, message = data_io_service.import_users(path)
    print(f"  {message}")
    pause()


def data_menu():
    if not _require_admin():
        return None
    items = [
        MenuItem("1", "u", "Export user data (CSV)", export_users_action),
        MenuItem("2", "b", "Export book data (JSON)", export_books_action),
        MenuItem("3", "i", "Import book data (JSON/CSV)", import_books_action),
        MenuItem("4", "p", "Import user data (JSON/CSV)", import_users_action),
    ]
    return run_menu("DATA IMPORT / EXPORT", items, back_label="Back")


# ----- backup & recovery -----------------------------------------------------
def create_backup_action():
    ok, message = backup_service.create_backup()
    print(f"  {message}")
    pause()


def list_backups_action():
    backups = backup_service.list_backups()
    if not backups:
        print("  No backups found.")
    for path in backups:
        print(f"  {path}")
    pause()


def restore_backup_action():
    backups = backup_service.list_backups()
    for path in backups:
        print(f"  {path}")
    name = _clean_path(prompt("Backup file name or full path"))
    if not confirm("Restore overwrites the current database. Continue?"):
        print("  Restore cancelled.")
        pause()
        return
    ok, message = backup_service.restore_backup(name)
    print(f"  {message}")
    pause()


def backup_menu():
    if not _require_admin():
        return None
    items = [
        MenuItem("1", "c", "Create backup now", create_backup_action),
        MenuItem("2", "l", "List backup files", list_backups_action),
        MenuItem("3", "r", "Restore from backup (confirmation required)", restore_backup_action),
    ]
    return run_menu("BACKUP & RECOVERY", items, back_label="Back")


# ----- system log ------------------------------------------------------------
def view_system_log_action():
    path = FILE_PATHS["log_file"]
    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = deque(handle, maxlen=30)
    except FileNotFoundError:
        print("  No log file has been created yet.")
        pause()
        return
    except OSError as exc:
        print(f"  Cannot read the log file: {exc}")
        pause()
        return
    print(f"\n  Last {len(lines)} log entries ({path}):")
    for line in lines:
        print("  " + line.rstrip())
    pause()


# ----- administrator main menu -----------------------------------------------
def admin_menu():
    if not _require_admin():
        return None
    user = auth_service.current_user
    items = [
        MenuItem("1", "u", "User management", user_management_menu),
        MenuItem("2", "b", "Book management", book_management_menu),
        MenuItem("3", "c", "Circulation management", circulation_management_menu),
        MenuItem("4", "s", "System statistics", statistics_menu),
        MenuItem("5", "d", "Data import / export", data_menu),
        MenuItem("6", "k", "Backup & recovery", backup_menu),
        MenuItem("7", "f", "Regular user functions", user_menu),
        MenuItem("8", "g", "View system log", view_system_log_action),
    ]
    return run_menu(f"ADMINISTRATOR MENU - {user.name}", items, back_label="Back (logout)")
