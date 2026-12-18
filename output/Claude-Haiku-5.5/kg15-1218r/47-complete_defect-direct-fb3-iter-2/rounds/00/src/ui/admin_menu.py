"""Administrator menus: user, book and circulation management, statistics, data and system tools."""

import os

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.borrow_service import borrow_service
from services.book_service import book_service
from services.data_service import data_service
from services.statistics_service import statistics_service
from services.user_service import user_service
from ui import user_menu
from ui.console import (
    Menu,
    MenuItem,
    ask,
    ask_fields,
    ask_password,
    confirm,
    pause,
    print_error,
    print_ok,
    print_result,
    print_section,
    print_table,
)
from ui.views import (
    LOAN_COLUMNS,
    QUEUE_COLUMNS,
    book_status_flow,
    print_book_detail,
    register_flow,
    require_admin,
    search_books_flow,
    show_books,
)
from utils.validators import validator

USER_COLUMNS = [
    ("student_id", "Student ID", 14),
    ("name", "Name", 12),
    ("role", "Role", 14),
    ("tel", "Contact", 18),
    ("created", "Created", 19),
]

STAT_ITEMS_SUMMARY = (
    ("total_books", "Total book titles"),
    ("total_copies", "Total copies"),
    ("total_users", "Total users"),
    ("active_loans", "Current loans"),
    ("active_reservations", "Current reservations"),
    ("overdue_loans", "Overdue loans"),
)


# ----------------------------------------------------------------------
# Administrator main menu
# ----------------------------------------------------------------------
def run_admin_menu():
    if not require_admin():
        return
    Menu(
        "ADMINISTRATOR MENU",
        [
            MenuItem("u", "User management", run_user_management),
            MenuItem("k", "Book management", run_book_management),
            MenuItem("c", "Circulation management", run_circulation_management),
            MenuItem("s", "System statistics and charts", run_statistics),
            MenuItem("e", "Data import / export", run_data_menu),
            MenuItem("t", "System tools (backup, restore, logs)", run_system_tools),
            MenuItem("m", "Regular user functions", user_menu.run_user_menu),
        ],
        back_label="Logout",
    ).run()


# ----------------------------------------------------------------------
# User management
# ----------------------------------------------------------------------
def run_user_management():
    if not require_admin():
        return
    Menu(
        "ADMIN > USER MANAGEMENT",
        [
            MenuItem("l", "List all users", list_users_flow),
            MenuItem("v", "View user details", view_user_flow),
            MenuItem("a", "Register new user", register_flow),
            MenuItem("u", "Update user information", update_user_flow),
            MenuItem("p", "Change user permission", change_permission_flow),
            MenuItem("d", "Delete user", delete_user_flow),
        ],
        back_label="Back to administrator menu",
    ).run()


def list_users_flow():
    users = user_service.get_all_users()
    rows = [
        {
            "student_id": u.student_id,
            "name": u.name,
            "role": u.role_name,
            "tel": u.tel or "-",
            "created": (u.create_time or "")[:19],
        }
        for u in users
    ]
    print_section(f"Registered users ({len(users)})")
    print_table(rows, USER_COLUMNS)
    pause()


def _find_user_or_report(student_id):
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_error(f"User '{student_id}' was not found.")
    return user


def view_user_flow():
    student_id = ask("Student ID", check=validator.validate_student_id)
    if student_id is None:
        return
    user = _find_user_or_report(student_id)
    if user is None:
        return
    print_section(f"User details: {user.student_id}")
    print(f"  Name       : {user.name}")
    print(f"  Role       : {user.role_name}")
    print(f"  Contact    : {user.tel or '-'}")
    print(f"  Created    : {(user.create_time or '')[:19]}")
    print(f"  Updated    : {(user.update_time or '')[:19]}")
    print(f"  Has active loans/reservations: {'yes' if user_service.has_active_records(user.student_id) else 'no'}")
    pause()


def update_user_flow():
    student_id = ask("Student ID to update", check=validator.validate_student_id)
    if student_id is None:
        return
    user = _find_user_or_report(student_id)
    if user is None:
        return
    print(f"  Current name: {user.name} | contact: {user.tel or '-'} (blank input keeps the current value)")
    data = ask_fields([
        ("name", "New name", validator.validate_name, False),
        ("tel", "New contact", validator.validate_tel, False),
    ])
    if data is None:
        print("Update cancelled.")
        return
    password = ask_password("New password (leave blank to keep)")
    if password:
        ok, err = validator.validate_password(password)
        if not ok:
            print_error(err)
            return
    name = data["name"] or None
    tel = data["tel"] or None
    if name is None and tel is None and not password:
        print("No changes were entered.")
        return
    ok, message = user_service.update_user(student_id, name=name, password=password or None, tel=tel)
    print_result(ok, message)


def change_permission_flow():
    operator = auth_service.current_student_id()
    student_id = ask("Student ID", check=validator.validate_student_id)
    if student_id is None:
        return
    user = _find_user_or_report(student_id)
    if user is None:
        return
    print(f"  Current role: {user.role_name}")
    role = ask("New role (1 = Administrator, 0 = Regular User)", check=validator.validate_role)
    if role is None:
        print("Change cancelled.")
        return
    if not confirm(f"Change the role of {student_id} to '{'Administrator' if role == '1' else 'Regular User'}'?"):
        print("Change cancelled.")
        return
    ok, message = user_service.set_permission(student_id, role == "1", operator_id=operator)
    print_result(ok, message)


def delete_user_flow():
    operator = auth_service.current_student_id()
    student_id = ask("Student ID to delete", check=validator.validate_student_id)
    if student_id is None:
        return
    if student_id == operator:
        print_error("You cannot delete the account you are logged in with.")
        return
    user = _find_user_or_report(student_id)
    if user is None:
        return
    if not confirm(f"Delete user '{user.name}' ({student_id})? Their circulation history will be removed."):
        print("Deletion cancelled.")
        return
    ok, message = user_service.delete_user(student_id)
    print_result(ok, message)


# ----------------------------------------------------------------------
# Book management
# ----------------------------------------------------------------------
def run_book_management():
    if not require_admin():
        return
    Menu(
        "ADMIN > BOOK MANAGEMENT",
        [
            MenuItem("a", "Add a book", add_book_flow),
            MenuItem("u", "Update book information", update_book_flow),
            MenuItem("d", "Delete a book", delete_book_flow),
            MenuItem("s", "Search books", search_books_flow),
            MenuItem("l", "List all books", list_books_flow),
            MenuItem("i", "Book details and status", book_status_flow),
        ],
        back_label="Back to administrator menu",
    ).run()


def add_book_flow():
    if not require_admin():
        return
    print_section("Add a new book")
    data = ask_fields([
        ("title", "Book title (1-30 characters)", validator.validate_book_name, True),
        ("book_id", "Book ID / ISBN (1-30 characters)", validator.validate_book_id, True),
        ("author", "Author (1-20 characters)", validator.validate_author, True),
        ("category", "Category (optional, max 10 characters)", validator.validate_category, False),
        ("publisher", "Publisher (optional, max 30 characters)", validator.validate_publisher, False),
        ("publish_time", "Publication date YYYY-MM-DD (optional)", validator.validate_optional_date, False),
        ("stock", "Stock quantity (non-negative integer)", validator.validate_stock, True),
    ])
    if data is None:
        print("Book entry cancelled.")
        return
    ok, message = book_service.add_book(
        book_name=data["title"],
        book_id=data["book_id"],
        auth=data["author"],
        category=data["category"] or None,
        publisher=data["publisher"] or None,
        publish_time=data["publish_time"] or None,
        num_storage=data["stock"],
    )
    print_result(ok, message)
    if ok:
        saved = book_service.get_book_by_id(data["book_id"])
        if saved is not None:
            print_book_detail(saved)


def update_book_flow():
    if not require_admin():
        return
    book_id = ask("Book ID to update", check=validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error(f"Book '{book_id}' was not found.")
        return
    print_book_detail(book)
    print("  (blank input keeps the current value)")
    data = ask_fields([
        ("book_name", "New title", validator.validate_book_name, False),
        ("auth", "New author", validator.validate_author, False),
        ("category", "New category", validator.validate_category, False),
        ("publisher", "New publisher", validator.validate_publisher, False),
        ("publish_time", "New publication date YYYY-MM-DD", validator.validate_optional_date, False),
        ("num_storage", "New stock quantity", validator.validate_stock, False),
    ])
    if data is None:
        print("Update cancelled.")
        return
    changes = {key: value for key, value in data.items() if value}
    if not changes:
        print("No changes were entered.")
        return
    ok, message = book_service.update_book(book_id, **changes)
    print_result(ok, message)
    if ok:
        updated = book_service.get_book_by_id(book_id)
        if updated is not None:
            print_section("Updated record (confirmed from database)")
            print_book_detail(updated)


def delete_book_flow():
    if not require_admin():
        return
    book_id = ask("Book ID to delete", check=validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error(f"Book '{book_id}' was not found.")
        return
    print_book_detail(book)
    if not confirm(f"Delete book '{book.book_name}' (ID {book_id})? Its circulation history will also be removed."):
        print("Deletion cancelled.")
        return
    ok, message = book_service.delete_book(book_id)
    print_result(ok, message)


def list_books_flow():
    print_section("All books")
    show_books(book_service.get_all_books())
    pause()


# ----------------------------------------------------------------------
# Circulation management
# ----------------------------------------------------------------------
def run_circulation_management():
    if not require_admin():
        return
    Menu(
        "ADMIN > CIRCULATION MANAGEMENT",
        [
            MenuItem("l", "List active loans", list_loans_flow),
            MenuItem("o", "List overdue loans", list_overdue_flow),
            MenuItem("r", "List reservation queues", list_reservations_flow),
        ],
        back_label="Back to administrator menu",
    ).run()


def list_loans_flow():
    loans = borrow_service.get_active_loans()
    print_section(f"Active loans ({len(loans)})")
    print_table(loans, LOAN_COLUMNS)
    pause()


def list_overdue_flow():
    loans = borrow_service.get_overdue_loans()
    print_section(f"Overdue loans ({len(loans)})")
    print_table(loans, LOAN_COLUMNS)
    pause()


def list_reservations_flow():
    queue = borrow_service.get_reservations()
    print_section(f"Reservations ({len(queue)})")
    print_table(queue, QUEUE_COLUMNS)
    pause()


# ----------------------------------------------------------------------
# Statistics
# ----------------------------------------------------------------------
def run_statistics():
    if not require_admin():
        return
    Menu(
        "ADMIN > SYSTEM STATISTICS",
        [
            MenuItem("s", "Overall summary", show_summary_flow),
            MenuItem("w", "Low-stock books (stock < 3)", show_low_stock_flow),
            MenuItem("f", "Circulation frequency ranking", show_frequency_flow),
            MenuItem("g", "Generate statistical charts (PNG)", generate_charts_flow),
        ],
        back_label="Back to administrator menu",
    ).run()


def show_summary_flow():
    summary = statistics_service.get_summary()
    print_section("System summary")
    for key, label in STAT_ITEMS_SUMMARY:
        print(f"  {label:<22}: {summary[key]}")
    pause()


def show_low_stock_flow():
    rows = statistics_service.get_low_stock_books()
    print_section(f"Books with insufficient stock ({len(rows)})")
    print_table(rows, [("book_name", "Title", 30), ("book_id", "Book ID", 14), ("stock", "Stock", 8), ("available", "Available", 10)])
    pause()


def show_frequency_flow():
    rows = statistics_service.get_circulation_frequency()
    print_section("Circulation frequency (most borrowed first)")
    print_table(rows, [("book_name", "Title", 30), ("book_id", "Book ID", 14), ("times", "Times borrowed", 15)])
    pause()


def generate_charts_flow():
    print_section("Generating charts")
    paths = statistics_service.generate_charts()
    if not paths:
        print_error("No charts were generated (no data, or matplotlib is unavailable). See the logs.")
    for path in paths:
        print_ok(f"Chart saved: {path}")
    pause()


# ----------------------------------------------------------------------
# Data import / export
# ----------------------------------------------------------------------
def run_data_menu():
    if not require_admin():
        return
    Menu(
        "ADMIN > DATA IMPORT / EXPORT",
        [
            MenuItem("u", "Export users to CSV", export_users_flow),
            MenuItem("b", "Export books to JSON", export_books_flow),
            MenuItem("i", "Import users (JSON or CSV)", lambda: import_flow("users")),
            MenuItem("k", "Import books (JSON or CSV)", lambda: import_flow("books")),
        ],
        back_label="Back to administrator menu",
    ).run()


def export_users_flow():
    path = data_service.export_users_csv()
    if path:
        print_ok(f"Users exported to: {path}")
    else:
        print_error("Export failed. Check the export directory permissions and the logs.")
    pause()


def export_books_flow():
    path = data_service.export_books_json()
    if path:
        print_ok(f"Books exported to: {path}")
    else:
        print_error("Export failed. Check the export directory permissions and the logs.")
    pause()


def import_flow(data_type):
    path = ask("Path to the JSON or CSV file")
    if path is None:
        print("Import cancelled.")
        return
    if not confirm(f"Import {data_type} from '{path}'?"):
        print("Import cancelled.")
        return
    ok, message = data_service.import_file(path, data_type)
    print_result(ok, message)
    pause()


# ----------------------------------------------------------------------
# System tools
# ----------------------------------------------------------------------
def run_system_tools():
    if not require_admin():
        return
    Menu(
        "ADMIN > SYSTEM TOOLS",
        [
            MenuItem("c", "Create a backup now", create_backup_flow),
            MenuItem("r", "Restore database from backup", restore_backup_flow),
            MenuItem("l", "List backup files", list_backups_flow),
            MenuItem("g", "View recent system log entries", view_log_flow),
        ],
        back_label="Back to administrator menu",
    ).run()


def create_backup_flow():
    path = backup_service.create_backup()
    if path:
        print_ok(f"Backup created: {path}")
    else:
        print_error("Backup failed. See the logs for details.")
    pause()


def list_backups_flow():
    backups = backup_service.list_backups()
    print_section(f"Backup files in {FILE_PATHS['backup_dir']}")
    if not backups:
        print("  (no backups found)")
    for index, path in enumerate(backups, start=1):
        print(f"  [{index}] {os.path.basename(path)}")
    pause()


def restore_backup_flow():
    backups = backup_service.list_backups()
    if not backups:
        print_error("No backup files were found.")
        return
    list_backups_flow_silent(backups)
    limit = len(backups)
    choice = ask(
        "Enter the backup number to restore",
        check=lambda text: (
            (text.isdigit() and 1 <= int(text) <= limit),
            f"Please enter a number between 1 and {limit}.",
        ),
    )
    if choice is None:
        print("Restore cancelled.")
        return
    selected = backups[int(choice) - 1]
    if not confirm(f"Restoring replaces the current database with {os.path.basename(selected)}. Continue?"):
        print("Restore cancelled.")
        return
    ok, message = backup_service.restore_backup(selected)
    print_result(ok, message)
    pause()


def list_backups_flow_silent(backups):
    print_section("Available backups (newest first)")
    for index, path in enumerate(backups, start=1):
        print(f"  [{index}] {os.path.basename(path)}")


def view_log_flow():
    try:
        with open(FILE_PATHS["log_file"], "r", encoding="utf-8") as handle:
            lines = handle.readlines()[-20:]
    except FileNotFoundError:
        print_error("No log file exists yet.")
        return
    except OSError as exc:
        print_error(f"The log file cannot be read: {exc.strerror or 'access error'}")
        return
    print_section("Recent system log entries")
    for line in lines:
        print(line.rstrip())
    pause()
