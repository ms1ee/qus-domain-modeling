"""Administrator menus: user, book, circulation, statistics and data management."""

import functools
import os

from cli import user_menu
from cli.console import Menu, MenuItem, ask_optional, ask_valid, confirm, print_section, print_table
from cli.views import (
    cancelled,
    print_book_details,
    print_books,
    print_records,
    print_users,
    register_user_flow,
    report,
)
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.import_export_service import import_export_service
from services.statistics_service import statistics_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.validators import validator


def admin_only(func):
    """Verify administrator permission before running a menu function."""

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_admin():
            print("  ! Access denied: administrator privileges are required.")
            return None
        return func(*args, **kwargs)

    return wrapper


def _non_empty(value: str) -> tuple[bool, str]:
    return (bool(value.strip()), "Path cannot be empty.")


def _choice_validator(options: tuple[str, ...]):
    return lambda value: (value.strip() in options, f"Enter one of: {', '.join(options)}.")


# ---------------------------------------------------------------- user management
def list_users() -> None:
    users = user_service.get_all_users()
    print_section(f"All users ({len(users)})")
    print_users(users)


def update_user_flow() -> None:
    print_section("Update user information")
    sid = ask_valid("Student ID of the user", validator.validate_student_id)
    if sid is None:
        return cancelled()
    user = user_service.get_user_by_id(sid)
    if user is None:
        return report(False, "User not found.")
    print_users([user])
    name = ask_optional("New name", validator.validate_name)
    if name is None:
        return cancelled()
    password = ask_optional("New password", validator.validate_password, strip=False)
    if password is None:
        return cancelled()
    tel = ask_optional("New contact", validator.validate_tel)
    if tel is None:
        return cancelled()
    ok, message = user_service.update_user(sid, name=name or None, password=password or None, tel=tel or None)
    report(ok, message)


def delete_user_flow() -> None:
    print_section("Delete user")
    sid = ask_valid("Student ID of the user to delete", validator.validate_student_id)
    if sid is None:
        return cancelled()
    current = auth_service.current_user
    if current is not None and sid == current.studentId:
        return report(False, "You cannot delete the account you are logged in with.")
    user = user_service.get_user_by_id(sid)
    if user is None:
        return report(False, "User not found.")
    print_users([user])
    if not confirm(f"Permanently delete user '{sid}' and all of their circulation records?"):
        return print("  Deletion cancelled.")
    ok, message = user_service.delete_user(sid)
    report(ok, message)


def change_permission_flow() -> None:
    print_section("Change user permission level")
    sid = ask_valid("Student ID of the user", validator.validate_student_id)
    if sid is None:
        return cancelled()
    user = user_service.get_user_by_id(sid)
    if user is None:
        return report(False, "User not found.")
    print_users([user])
    role = ask_valid("New role: 1 = Administrator, 0 = Regular user", _choice_validator(("0", "1")))
    if role is None:
        return cancelled()
    make_admin = role.strip() == "1"
    current = auth_service.current_user
    if current is not None and sid == current.studentId and not make_admin:
        return report(False, "You cannot remove your own administrator rights.")
    if not confirm(f"Change the role of '{sid}' to {'Administrator' if make_admin else 'Regular user'}?"):
        return print("  Change cancelled.")
    ok, message = user_service.set_permission(sid, make_admin)
    report(ok, message)


@admin_only
def user_management_menu() -> None:
    Menu("USER MANAGEMENT", [
        MenuItem("1", "l", "List all users", list_users),
        MenuItem("2", "a", "Register a new user", register_user_flow),
        MenuItem("3", "e", "Update user information", update_user_flow),
        MenuItem("4", "x", "Delete user", delete_user_flow),
        MenuItem("5", "p", "Change user permission level", change_permission_flow),
        MenuItem("6", "h", "View a user's circulation history", lambda: user_menu.history_flow()),
    ], back_label="Back to administrator menu").run()


# ---------------------------------------------------------------- book management
def add_book_flow() -> None:
    print_section("Add a new book")
    title = ask_valid("Book title (1-30 characters)", validator.validate_book_name)
    if title is None:
        return cancelled()
    book_id = ask_valid("Book ID / ISBN (letters, digits, - _ . ; max 30)", validator.validate_book_id)
    if book_id is None:
        return cancelled()
    author = ask_valid("Author (1-20 characters)", validator.validate_author)
    if author is None:
        return cancelled()
    category = ask_valid("Category (optional, max 10 characters)", validator.validate_category)
    if category is None:
        return cancelled()
    publisher = ask_valid("Publisher (optional, max 30 characters)", validator.validate_publisher)
    if publisher is None:
        return cancelled()
    publish_time = ask_valid("Publication date (YYYY-MM-DD, optional)", validator.validate_optional_date)
    if publish_time is None:
        return cancelled()
    stock = ask_valid("Stock quantity (non-negative integer)", validator.validate_non_negative_int)
    if stock is None:
        return cancelled()
    ok, message = book_service.add_book(title, book_id, author, category or None, publisher or None,
                                        publish_time or None, int(stock))
    report(ok, message)


def list_books() -> None:
    books = book_service.get_all_books()
    print_section(f"All books ({len(books)})")
    print_books(books)


def update_book_flow() -> None:
    print_section("Update book information")
    book_id = ask_valid("Book ID to update", validator.validate_book_id)
    if book_id is None:
        return cancelled()
    book = book_service.get_book_by_id(book_id)
    if book is None:
        return report(False, "Book not found.")
    print_book_details(book)
    title = ask_optional("New title", validator.validate_book_name)
    if title is None:
        return cancelled()
    author = ask_optional("New author", validator.validate_author)
    if author is None:
        return cancelled()
    category = ask_optional("New category", validator.validate_category)
    if category is None:
        return cancelled()
    publisher = ask_optional("New publisher", validator.validate_publisher)
    if publisher is None:
        return cancelled()
    publish_time = ask_optional("New publication date (YYYY-MM-DD)", validator.validate_optional_date)
    if publish_time is None:
        return cancelled()
    stock = ask_optional("New stock quantity", validator.validate_non_negative_int)
    if stock is None:
        return cancelled()
    ok, message = book_service.update_book(
        book_id,
        book_name=title or None,
        author=author or None,
        category=category or None,
        publisher=publisher or None,
        publish_time=publish_time or None,
        num_storage=int(stock) if stock else None,
    )
    report(ok, message)


def delete_book_flow() -> None:
    print_section("Delete book")
    book_id = ask_valid("Book ID to delete", validator.validate_book_id)
    if book_id is None:
        return cancelled()
    book = book_service.get_book_by_id(book_id)
    if book is None:
        return report(False, "Book not found.")
    print_book_details(book)
    if not confirm(f"Permanently delete book '{book.bookName}' (ID: {book_id})?"):
        return print("  Deletion cancelled.")
    ok, message = book_service.delete_book(book_id)
    report(ok, message)


def import_books_action() -> None:
    path = ask_valid("Path to a JSON or CSV file", _non_empty)
    if path is None:
        return cancelled()
    ok, message = import_export_service.import_books(path)
    report(ok, message)


def export_books_action() -> None:
    path = import_export_service.export_books_json()
    report(bool(path), f"Books exported to {path}" if path else "Export failed. See logs/system.log.")


@admin_only
def book_management_menu() -> None:
    Menu("BOOK MANAGEMENT", [
        MenuItem("1", "a", "Add a book", add_book_flow),
        MenuItem("2", "l", "List all books", list_books),
        MenuItem("3", "e", "Update book information", update_book_flow),
        MenuItem("4", "x", "Delete book", delete_book_flow),
        MenuItem("5", "s", "Search books", user_menu.search_books_flow),
        MenuItem("6", "i", "Batch import books (JSON/CSV)", import_books_action),
        MenuItem("7", "o", "Batch export books (JSON)", export_books_action),
        MenuItem("8", "d", "Book details and circulation status", user_menu.book_status_flow),
    ], back_label="Back to administrator menu").run()


# ---------------------------------------------------------------- circulation management
def list_active_loans() -> None:
    print_records("Active loans", borrow_service.get_active_loans())


def list_reservations() -> None:
    print_records("Reservation queue", borrow_service.get_active_reservations())


@admin_only
def circulation_menu() -> None:
    Menu("CIRCULATION MANAGEMENT", [
        MenuItem("1", "b", "Borrow a book for a student", lambda: user_menu.borrow_flow()),
        MenuItem("2", "r", "Return a book for a student", lambda: user_menu.return_flow()),
        MenuItem("3", "v", "Reserve a book for a student", lambda: user_menu.reserve_flow()),
        MenuItem("4", "l", "List active loans", list_active_loans),
        MenuItem("5", "q", "List reservation queues", list_reservations),
        MenuItem("6", "h", "View a student's circulation history", lambda: user_menu.history_flow()),
        MenuItem("7", "s", "Book circulation status", user_menu.book_status_flow),
    ], back_label="Back to administrator menu").run()


# ---------------------------------------------------------------- statistics
def show_low_stock() -> None:
    books = book_service.get_low_stock_books()
    print_section(f"Books with insufficient stock (fewer than 5 copies): {len(books)}")
    print_table([{"bookName": b.bookName, "bookId": b.bookId, "numStorage": b.numStorage} for b in books],
                [("bookName", "Title"), ("bookId", "Book ID"), ("numStorage", "Current stock")])


def show_frequency() -> None:
    rows = statistics_service.get_circulation_frequency()
    print_section("Circulation frequency (most circulated first)")
    print_table(rows, [("BookId", "Book ID"), ("BookName", "Title"), ("Times", "Times circulated")])


def show_overview() -> None:
    overview = statistics_service.get_overview()
    print_section("System overview")
    print(f"  Total books          : {overview['total_books']}")
    print(f"  Total users          : {overview['total_users']}")
    print(f"  Current loans        : {overview['active_loans']}")
    print(f"  Current reservations : {overview['active_reservations']}")
    show_low_stock()


def generate_charts_action() -> None:
    paths = statistics_service.generate_charts()
    if not paths:
        return report(False, "No chart generated (no data available or matplotlib is not installed).")
    for path in paths:
        report(True, f"Chart saved: {path}")


@admin_only
def statistics_menu() -> None:
    Menu("SYSTEM STATISTICS", [
        MenuItem("1", "o", "Overview (totals, loans, reservations, low stock)", show_overview),
        MenuItem("2", "l", "Books with insufficient stock", show_low_stock),
        MenuItem("3", "f", "Circulation frequency ranking", show_frequency),
        MenuItem("4", "c", "Generate statistical charts (PNG)", generate_charts_action),
    ], back_label="Back to administrator menu").run()


# ---------------------------------------------------------------- data management
def backup_now() -> None:
    path = backup_service.create_backup()
    report(bool(path), f"Backup created: {path}" if path else "Backup failed. See logs/system.log.")


def restore_backup_flow() -> None:
    backups = backup_service.list_backups()
    if not backups:
        return report(False, f"No backup files found in {FILE_PATHS['backup_dir']}.")
    shown = backups[:20]
    print_section("Available backups (newest first)")
    for index, path in enumerate(shown, start=1):
        print(f"  [{index}] {os.path.basename(path)}")
    choice = ask_valid(
        "Enter the backup number to restore",
        lambda v: (v.strip().isdigit() and 1 <= int(v.strip()) <= len(shown), "Enter a valid backup number."),
    )
    if choice is None:
        return cancelled()
    if not confirm("Restoring replaces ALL current data with the backup. Continue?"):
        return print("  Restore cancelled.")
    ok = backup_service.restore_backup(shown[int(choice.strip()) - 1])
    report(ok, "Database restored successfully." if ok else "Restore failed. See logs/system.log.")


def export_users_action() -> None:
    path = import_export_service.export_users_csv()
    report(bool(path), f"Users exported to {path}" if path else "Export failed. See logs/system.log.")


def import_users_action() -> None:
    path = ask_valid("Path to a JSON or CSV user file", _non_empty)
    if path is None:
        return cancelled()
    ok, message = import_export_service.import_users(path)
    report(ok, message)


def cleanup_charts_action() -> None:
    removed = chart_generator.remove_old_charts(30)
    report(True, f"Removed {removed} chart file(s) older than 30 days.")


@admin_only
def data_menu() -> None:
    Menu("DATA BACKUP, IMPORT AND EXPORT", [
        MenuItem("1", "b", "Create database backup now", backup_now),
        MenuItem("2", "r", "Restore database from a backup", restore_backup_flow),
        MenuItem("3", "u", "Export users (CSV)", export_users_action),
        MenuItem("4", "k", "Export books (JSON)", export_books_action),
        MenuItem("5", "i", "Import users (JSON/CSV)", import_users_action),
        MenuItem("6", "m", "Import books (JSON/CSV)", import_books_action),
        MenuItem("7", "c", "Remove chart files older than 30 days", cleanup_charts_action),
    ], back_label="Back to administrator menu").run()


# ---------------------------------------------------------------- top-level admin menu
@admin_only
def run_admin_menu() -> None:
    admin = auth_service.current_user
    Menu(f"ADMINISTRATOR MENU - {admin.name} ({admin.studentId})", [
        MenuItem("1", "u", "User management", user_management_menu),
        MenuItem("2", "k", "Book management", book_management_menu),
        MenuItem("3", "c", "Circulation management", circulation_menu),
        MenuItem("4", "t", "System statistics", statistics_menu),
        MenuItem("5", "d", "Data backup, import and export", data_menu),
        MenuItem("6", "p", "Regular user functions", lambda: user_menu.run_user_menu(as_submenu=True)),
    ], back_label="Logout").run()
