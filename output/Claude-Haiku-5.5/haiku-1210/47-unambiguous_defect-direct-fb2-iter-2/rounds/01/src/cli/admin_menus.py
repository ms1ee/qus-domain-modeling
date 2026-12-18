"""Administrator menus: users, books, circulation, statistics, data and backups."""
import functools

from cli.book_views import (BOOK_COLUMNS, LOAN_COLUMNS, QUEUE_COLUMNS, book_status_flow,
                            print_books, search_books_menu)
from cli.console import (MenuItem, ask, ask_password, ask_valid, confirm, print_result,
                         print_table, print_title, run_menu)
from cli.help_views import help_menu
from cli.user_menus import register_flow, user_menu
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.stats_service import stats_service
from services.user_service import user_service
from config.settings import LOW_STOCK_THRESHOLD
from utils.validators import validator

USER_COLUMNS = [
    ("StudentId", "Student ID"),
    ("Name", "Name"),
    ("IsAdmin", "Admin (1=yes)"),
    ("tel", "Contact"),
    ("CreateTime", "Created"),
]
ACTIVE_LOAN_COLUMNS = [
    ("StudentId", "Student ID"),
    ("Name", "Name"),
    ("BookId", "Book ID"),
    ("BookName", "Title"),
    ("BorrowTime", "Borrow date"),
    ("DueDate", "Due date"),
    ("Status", "Status"),
]
QUEUE_VIEW_COLUMNS = [
    ("BookId", "Book ID"),
    ("BookName", "Title"),
    ("BookingState", "Queue no."),
    ("StudentId", "Student ID"),
    ("Name", "Name"),
]


def _admin_only(func):
    """Decorator: verify administrator permission before running a menu or action."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_admin():
            print_result(False, "Permission denied: this function is for administrators only.")
            return None
        return func(*args, **kwargs)
    return wrapper


# ----- top level --------------------------------------------------------------
@_admin_only
def regular_user_functions():
    user_menu(top_level=False)
    return auth_service.current_user is None


@_admin_only
def admin_menu(top_level=True):
    admin = auth_service.current_user
    if admin is None:
        return
    items = [
        MenuItem("1", "User management", user_management_menu, "u"),
        MenuItem("2", "Book management", book_management_menu, "g"),
        MenuItem("3", "Circulation management", circulation_menu, "c"),
        MenuItem("4", "System statistics", statistics_menu, "t"),
        MenuItem("5", "Data export", export_menu, "x"),
        MenuItem("6", "Data import", import_menu, "i"),
        MenuItem("7", "Backup and recovery", backup_menu, "p"),
        MenuItem("8", "Regular user functions", regular_user_functions, "y"),
    ]
    run_menu(
        f"Administrator Menu - {admin['Name']} ({admin['StudentId']})",
        items,
        back_label="Logout" if top_level else "Back to previous menu",
        help_action=help_menu,
    )


# ----- user management --------------------------------------------------------
@_admin_only
def user_management_menu():
    items = [
        MenuItem("1", "List all users", list_users, "l"),
        MenuItem("2", "View user details", view_user, "v"),
        MenuItem("3", "Register new user", register_flow, "a"),
        MenuItem("4", "Update user information", update_user_flow, "e"),
        MenuItem("5", "Change user role (admin / regular)", change_role_flow, "p"),
        MenuItem("6", "Delete user", delete_user_flow, "d"),
    ]
    run_menu("User Management", items, back_label="Back to admin menu")


@_admin_only
def list_users():
    print_table(user_service.get_all_users(), USER_COLUMNS)


@_admin_only
def view_user():
    sid = ask("Student ID")
    user = user_service.get_user_by_id(sid)
    if not user:
        print_result(False, f"User '{sid}' was not found.")
        return
    records = borrow_service.get_user_records(sid) or {"borrowed": [], "reservations": []}
    print_title(f"User {user['StudentId']}")
    print(f"  Name        : {user['Name']}")
    print(f"  Role        : {'administrator' if int(user['IsAdmin'] or 0) == 1 else 'regular user'}")
    print(f"  Contact     : {user['tel'] or '-'}")
    print(f"  Created     : {user['CreateTime']}")
    print(f"  Books on loan: {len(records['borrowed'])}   Reservations: {len(records['reservations'])}")


@_admin_only
def update_user_flow():
    sid = ask("Student ID of the user to update")
    user = user_service.get_user_by_id(sid)
    if not user:
        print_result(False, f"User '{sid}' was not found.")
        return
    print(f"  Current name: {user['Name']}   contact: {user['tel'] or '-'}")
    print("  Press Enter to keep the current value.")
    name = ask_valid("New name", validator.validate_name, allow_empty=True)
    tel = ask_valid("New contact", validator.validate_tel, allow_empty=True)
    password = ""
    if confirm("Change the password?"):
        password = ask_password("New password")
    ok, msg = user_service.update_user(sid, name=name or None, password=password or None, tel=tel or None)
    print_result(ok, msg)


@_admin_only
def change_role_flow():
    sid = ask("Student ID of the user")
    user = user_service.get_user_by_id(sid)
    if not user:
        print_result(False, f"User '{sid}' was not found.")
        return
    choice = ask("Enter 1 for administrator or 0 for regular user")
    if choice not in ("0", "1"):
        print_result(False, "Invalid choice. Enter 1 or 0.")
        return
    ok, msg = user_service.set_admin_role(sid, choice == "1")
    print_result(ok, msg)


@_admin_only
def delete_user_flow():
    sid = ask("Student ID of the user to delete")
    user = user_service.get_user_by_id(sid)
    if not user:
        print_result(False, f"User '{sid}' was not found.")
        return
    print(f"  User to delete: {user['Name']} ({user['StudentId']})")
    if not confirm(f"Permanently delete user '{sid}' and their circulation history?"):
        print("  Deletion cancelled.")
        return
    ok, msg = user_service.delete_user(sid)
    print_result(ok, msg)


# ----- book management --------------------------------------------------------
@_admin_only
def book_management_menu():
    items = [
        MenuItem("1", "Add a book", add_book_flow, "a"),
        MenuItem("2", "Update book information", update_book_flow, "e"),
        MenuItem("3", "Delete a book", delete_book_flow, "d"),
        MenuItem("4", "Search books", search_books_menu, "s"),
        MenuItem("5", "List all books", list_books, "l"),
        MenuItem("6", "Book status query", book_status_flow, "k"),
    ]
    run_menu("Book Management", items, back_label="Back to admin menu")


@_admin_only
def add_book_flow():
    print_title("Add a new book")
    book_id = ask_valid("Book ID (1-30 chars, ISBN recommended)", validator.validate_book_id)
    if book_service.get_book_by_id(book_id):
        print_result(False, f"Book ID '{book_id}' already exists. Use 'Update book' instead.")
        return
    name = ask_valid("Title (1-30 characters)", validator.validate_book_name)
    author = ask_valid("Author (1-20 characters)", validator.validate_author)
    category = ask_valid("Category (optional, max 10)", validator.validate_category, allow_empty=True)
    publisher = ask_valid("Publisher (optional, max 30)", validator.validate_publisher, allow_empty=True)
    publish_time = ask_valid("Publication date YYYY-MM-DD (optional)",
                             validator.validate_optional_date, allow_empty=True)
    stock = ask_valid("Stock quantity (non-negative integer)", validator.validate_stock)
    ok, msg = book_service.add_book(name, book_id, author, category or None, publisher or None,
                                    publish_time or None, int(stock))
    print_result(ok, msg)


@_admin_only
def update_book_flow():
    book_id = ask("Book ID to update")
    book = book_service.get_book_by_id(book_id)
    if not book:
        print_result(False, f"Book '{book_id}' was not found.")
        return
    print_books([book])
    print("  Press Enter to keep the current value.")
    name = ask_valid("New title", validator.validate_book_name, allow_empty=True)
    author = ask_valid("New author", validator.validate_author, allow_empty=True)
    category = ask_valid("New category", validator.validate_category, allow_empty=True)
    publisher = ask_valid("New publisher", validator.validate_publisher, allow_empty=True)
    publish_time = ask_valid("New publication date", validator.validate_optional_date, allow_empty=True)
    stock = ask_valid("New total stock quantity", validator.validate_stock, allow_empty=True)
    ok, msg = book_service.update_book(
        book_id,
        book_name=name or None,
        auth=author or None,
        category=category or None,
        publisher=publisher or None,
        publish_time=publish_time or None,
        num_storage=stock or None,
    )
    print_result(ok, msg)


@_admin_only
def delete_book_flow():
    book_id = ask("Book ID to delete")
    book = book_service.get_book_by_id(book_id)
    if not book:
        print_result(False, f"Book '{book_id}' was not found.")
        return
    print_books([book])
    if not confirm(f"Delete book '{book['BookName']}' ({book_id})?"):
        print("  Deletion cancelled.")
        return
    ok, msg = book_service.delete_book(book_id)
    print_result(ok, msg)


@_admin_only
def list_books():
    print_table(book_service.get_all_books(), BOOK_COLUMNS)


# ----- circulation ------------------------------------------------------------
@_admin_only
def circulation_menu():
    items = [
        MenuItem("1", "List active loans", list_loans, "l"),
        MenuItem("2", "List overdue loans", list_overdue, "o"),
        MenuItem("3", "View reservation queues", list_queues, "v"),
    ]
    run_menu("Circulation Management", items, back_label="Back to admin menu")


@_admin_only
def list_loans():
    print_table(borrow_service.list_active_loans(), ACTIVE_LOAN_COLUMNS)


@_admin_only
def list_overdue():
    print_table(borrow_service.list_active_loans(overdue_only=True), ACTIVE_LOAN_COLUMNS)


@_admin_only
def list_queues():
    print_table(borrow_service.list_reservation_queues(), QUEUE_VIEW_COLUMNS)


# ----- statistics -------------------------------------------------------------
@_admin_only
def statistics_menu():
    items = [
        MenuItem("1", "System overview and statistics", show_statistics, "o"),
        MenuItem("2", "Generate statistical charts (PNG)", generate_charts_action, "g"),
    ]
    run_menu("System Statistics", items, back_label="Back to admin menu")


@_admin_only
def show_statistics():
    overview = stats_service.get_overview()
    if overview is None:
        print_result(False, "Could not load statistics. See logs/system.log.")
        return
    print_title("System overview")
    print(f"  Total books          : {overview['total_books']}")
    print(f"  Total users          : {overview['total_users']}")
    print(f"  Current loans        : {overview['active_loans']}")
    print(f"  Overdue loans        : {overview['overdue_loans']}")
    print(f"  Current reservations : {overview['active_reservations']}")
    print(f"\n  Books with insufficient stock (stock quantity < {LOW_STOCK_THRESHOLD}):")
    print_table(overview["low_stock"], [
        ("BookId", "Book ID"), ("BookName", "Title"), ("NumStorage", "Stock quantity"),
    ])
    print("\n  Circulation frequency (most circulated first):")
    print_table(overview["circulation"], [
        ("BookId", "Book ID"), ("BookName", "Title"), ("Times", "Circulation count"),
    ])


@_admin_only
def generate_charts_action():
    paths = stats_service.generate_charts()
    if not paths:
        print_result(False, "No charts were generated (no data or a chart error occurred).")
        return
    print_result(True, f"{len(paths)} chart(s) saved:")
    for path in paths:
        print(f"    {path}")


# ----- data export and import -------------------------------------------------
def _optional_path(label):
    raw = ask(label)
    return raw.strip().strip('"').strip("'") or None


def _print_errors(errors):
    for line in errors[:10]:
        print(f"    - {line}")
    if len(errors) > 10:
        print(f"    ... and {len(errors) - 10} more")


@_admin_only
def export_menu():
    items = [
        MenuItem("1", "Export users to CSV (no passwords)", export_users_action, "u"),
        MenuItem("2", "Export books to JSON", export_books_action, "b"),
    ]
    run_menu("Data Export", items, back_label="Back to admin menu")


@_admin_only
def export_users_action():
    path = backup_service.export_users_csv(_optional_path("Output file (Enter for default in data/export)"))
    print_result(bool(path), f"Users exported to {path}" if path
                 else "Export failed. Check the path and permissions (see logs/system.log).")


@_admin_only
def export_books_action():
    path = backup_service.export_books_json(_optional_path("Output file (Enter for default in data/export)"))
    print_result(bool(path), f"Books exported to {path}" if path
                 else "Export failed. Check the path and permissions (see logs/system.log).")


@_admin_only
def import_menu():
    items = [
        MenuItem("1", "Import users (.json or .csv)", import_users_action, "u"),
        MenuItem("2", "Import books (.json or .csv)", import_books_action, "b"),
    ]
    run_menu("Data Import", items, back_label="Back to admin menu")


@_admin_only
def import_users_action():
    path = _optional_path("Path to the .json or .csv file")
    result = backup_service.import_users(path) if path else None
    if result is None:
        print_result(False, "Import failed: file not found, unreadable or unsupported. Use .json or .csv.")
        return
    added, errors = result
    print_result(added > 0, f"Imported {added} user(s).")
    _print_errors(errors)


@_admin_only
def import_books_action():
    path = _optional_path("Path to the .json or .csv file")
    result = backup_service.import_books(path) if path else None
    if result is None:
        print_result(False, "Import failed: file not found, unreadable or unsupported. Use .json or .csv.")
        return
    added, errors = result
    print_result(added > 0, f"Imported {added} book(s).")
    _print_errors(errors)


# ----- backup and recovery ----------------------------------------------------
@_admin_only
def backup_menu():
    items = [
        MenuItem("1", "Create a backup now", backup_now_action, "b"),
        MenuItem("2", "List backups", list_backups_action, "l"),
        MenuItem("3", "Restore from a backup", restore_backup_flow, "r"),
    ]
    run_menu("Backup and Recovery", items, back_label="Back to admin menu")


@_admin_only
def backup_now_action():
    path = backup_service.backup_database()
    print_result(bool(path), f"Backup created: {path}" if path else "Backup failed. See logs/system.log.")


@_admin_only
def list_backups_action():
    backups = backup_service.list_backups()
    if not backups:
        print("  (no backup files found)")
        return
    for index, path in enumerate(backups, start=1):
        print(f"  [{index}] {path}")


@_admin_only
def restore_backup_flow():
    backups = backup_service.list_backups()
    if not backups:
        print_result(False, "No backup files found in data/backup.")
        return
    list_backups_action()
    choice = ask("Enter the backup number to restore")
    if not choice.isdigit() or not 1 <= int(choice) <= len(backups):
        print_result(False, "Invalid selection.")
        return
    selected = backups[int(choice) - 1]
    if not confirm("Restore the database from this backup? Current data will be replaced "
                   "(a safety backup is made first)."):
        print("  Restore cancelled.")
        return
    ok = backup_service.restore_backup(selected)
    print_result(ok, "Database restored successfully." if ok
                 else "Restore failed. See logs/system.log for details.")


_ = LOAN_COLUMNS, QUEUE_COLUMNS  # column layouts kept for reuse by other screens
