"""Administrator menus: user, book, circulation, statistics and data management."""

from config.settings import LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.import_export_service import import_export_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui.console import (Menu, MenuItem, ask, ask_password, confirm, pause, print_book_detail,
                        print_book_table, print_loan_table, print_result, print_section,
                        print_title, print_user_table, read_input)
from ui.help import show_help_menu
from ui.user_menu import (book_status_flow, borrow_flow, cancel_reservation_flow, return_flow,
                          search_flow, show_user_menu)
from utils.chart_generator import chart_generator
from utils.validators import validator


# ---------------------------------------------------------------- user management

def _ask_existing_user():
    sid = ask("Student ID (! to cancel): ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
    return user


def user_list_flow():
    print_section("All users")
    print_user_table(user_service.get_all_users())
    pause()


def user_view_flow():
    print_section("View user")
    user = _ask_existing_user()
    if user is not None:
        print(f"  Student ID : {user.student_id}")
        print(f"  Name       : {user.name}")
        print(f"  Role       : {user.role_name}")
        print(f"  Contact    : {user.contact or '-'}")
        print(f"  Created    : {user.create_time or '-'}")
        print(f"  Updated    : {user.update_time or '-'}")
    pause()


def user_add_flow():
    print_section("Add user")
    sid = ask("Student ID (1-20 letters/digits): ", validator.validate_student_id)
    name = ask("Name: ", validator.validate_name)
    password = ask_password("Initial password (6-32 characters): ", validator.validate_password)
    tel = ask("Contact (optional): ", validator.validate_contact, optional=True)
    is_admin = confirm("Grant administrator privileges?")
    ok, message = user_service.create_user(sid, name, password, tel=tel or None,
                                           is_admin=1 if is_admin else 0)
    print_result(ok, message)
    pause()


def user_update_flow():
    print_section("Update user (leave a field empty to keep it)")
    user = _ask_existing_user()
    if user is None:
        pause()
        return
    name = ask("New name: ", validator.validate_name, optional=True)
    password = ask_password("New password: ", validator.validate_password, optional=True)
    tel = ask("New contact: ", validator.validate_contact, optional=True)
    ok, message = user_service.update_user(user.student_id, name=name or None,
                                           password=password or None, tel=tel or None)
    print_result(ok, message)
    pause()


def user_delete_flow():
    print_section("Delete user")
    user = _ask_existing_user()
    if user is None:
        pause()
        return
    current = auth_service.current_user
    if current is not None and current.student_id == user.student_id:
        print("  You cannot delete the account you are logged in with.")
        pause()
        return
    if not confirm(f"Delete user '{user.student_id}' ({user.name})? This cannot be undone."):
        print("  Deletion cancelled.")
        pause()
        return
    ok, message = user_service.delete_user(user.student_id)
    print_result(ok, message)
    pause()


def user_privilege_flow():
    print_section("Change privilege level")
    user = _ask_existing_user()
    if user is None:
        pause()
        return
    target = "regular user" if user.admin else "administrator"
    if not confirm(f"Change '{user.student_id}' to {target}?"):
        print("  Change cancelled.")
        pause()
        return
    ok, message = user_service.set_admin_role(user.student_id, not user.admin)
    print_result(ok, message)
    pause()


def build_user_management_menu():
    return Menu(
        "USER MANAGEMENT",
        [
            MenuItem("1", "l", "List all users", user_list_flow),
            MenuItem("2", "v", "View user details", user_view_flow),
            MenuItem("3", "a", "Add user", user_add_flow),
            MenuItem("4", "e", "Update user", user_update_flow),
            MenuItem("5", "d", "Delete user (confirmation required)", user_delete_flow),
            MenuItem("6", "p", "Change privilege level", user_privilege_flow),
        ],
        footer_label="Back to administrator menu",
        help_func=show_help_menu,
    )


# ---------------------------------------------------------------- book management

def book_list_flow():
    print_section("All books")
    print_book_table(book_service.get_all_books())
    pause()


def book_add_flow():
    print_section("Add a book (all fields are required except the optional ones)")
    title = ask("Title (1-30 characters): ", validator.validate_book_name)
    book_id = ask("Book ID (unique, ISBN recommended): ", validator.validate_book_id)
    author = ask("Author (1-20 characters): ", validator.validate_author)
    category = ask("Category (optional, up to 10 characters): ", validator.validate_category, optional=True)
    publisher = ask("Publisher (optional): ", validator.validate_publisher, optional=True)
    publish_time = ask("Publication date (optional, YYYY-MM-DD): ",
                       validator.validate_optional_date, optional=True)
    stock = ask("Stock quantity (0 or more): ", validator.validate_non_negative_int)
    ok, message = book_service.add_book(title, book_id, author, category=category or None,
                                        publisher=publisher or None,
                                        publish_time=publish_time or None,
                                        num_storage=validator.parse_int(stock))
    print_result(ok, message)
    pause()


def book_update_flow():
    print_section("Update a book (leave a field empty to keep it)")
    book_id = ask("Book ID (! to cancel): ", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  Book not found.")
        pause()
        return
    print()
    print_book_detail(book)
    print()
    title = ask("New title: ", validator.validate_book_name, optional=True)
    author = ask("New author: ", validator.validate_author, optional=True)
    category = ask("New category: ", validator.validate_category, optional=True)
    publisher = ask("New publisher: ", validator.validate_publisher, optional=True)
    publish_time = ask("New publication date (YYYY-MM-DD): ", validator.validate_optional_date, optional=True)
    stock = ask("New stock quantity: ", validator.validate_non_negative_int, optional=True)
    ok, message = book_service.update_book(
        book.book_id,
        book_name=title or None,
        auth=author or None,
        category=category or None,
        publisher=publisher or None,
        publish_time=publish_time or None,
        num_storage=validator.parse_int(stock) if stock else None,
    )
    print_result(ok, message)
    pause()


def book_delete_flow():
    print_section("Delete a book")
    book_id = ask("Book ID (! to cancel): ", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  Book not found.")
        pause()
        return
    if not confirm(f"Delete book '{book.title}' (ID: {book.book_id})? This cannot be undone."):
        print("  Deletion cancelled.")
        pause()
        return
    ok, message = book_service.delete_book(book.book_id)
    print_result(ok, message)
    pause()


def build_book_management_menu():
    return Menu(
        "BOOK MANAGEMENT",
        [
            MenuItem("1", "l", "List all books", book_list_flow),
            MenuItem("2", "f", "Search books", search_flow),
            MenuItem("3", "i", "Book status query", book_status_flow),
            MenuItem("4", "a", "Add book", book_add_flow),
            MenuItem("5", "e", "Update book", book_update_flow),
            MenuItem("6", "d", "Delete book (confirmation required)", book_delete_flow),
        ],
        footer_label="Back to administrator menu",
        help_func=show_help_menu,
    )


# ---------------------------------------------------------------- circulation management

def loans_active_flow():
    print_section("Active loans")
    print_loan_table(borrow_service.get_all_active_loans())
    pause()


def loans_overdue_flow():
    print_section("Overdue loans")
    print_loan_table(borrow_service.get_overdue_loans())
    pause()


def reservation_queue_flow():
    print_section("Reservation queues")
    print_loan_table(borrow_service.get_reservation_queue())
    pause()


def build_circulation_menu():
    return Menu(
        "CIRCULATION MANAGEMENT",
        [
            MenuItem("1", "l", "Active loans", loans_active_flow),
            MenuItem("2", "o", "Overdue loans", loans_overdue_flow),
            MenuItem("3", "q", "Reservation queues", reservation_queue_flow),
            MenuItem("4", "b", "Borrow on behalf of a student", borrow_flow),
            MenuItem("5", "t", "Return on behalf of a student", return_flow),
            MenuItem("6", "c", "Cancel a reservation", cancel_reservation_flow),
        ],
        footer_label="Back to administrator menu",
        help_func=show_help_menu,
    )


# ---------------------------------------------------------------- statistics

def stats_summary_flow():
    print_section("System summary")
    summary = stats_service.get_summary()
    if summary is None:
        print("  Could not load statistics.")
    else:
        print(f"  Total books           : {summary['total_books']}")
        print(f"  Total users           : {summary['total_users']}")
        print(f"  Total copies          : {summary['total_copies']}")
        print(f"  Available copies      : {summary['available_copies']}")
        print(f"  Current loans         : {summary['current_loans']}")
        print(f"  Reservations (queued) : {summary['reservations']}")
        print(f"  Overdue loans         : {summary['overdue_loans']}")
    pause()


def stats_low_stock_flow():
    print_section(f"Books with insufficient stock (fewer than {LOW_STOCK_THRESHOLD} copies)")
    rows = stats_service.get_low_stock_books()
    if not rows:
        print("  No books are low on stock.")
    for row in rows:
        print(f"  {row['title']:<40} stock: {row['stock']}   (ID: {row['book_id']})")
    pause()


def stats_frequency_flow():
    print_section("Circulation frequency (most borrowed first)")
    rows = stats_service.get_circulation_frequency()
    if not rows:
        print("  No books found.")
    for index, row in enumerate(rows, start=1):
        print(f"  {index:>3}. {row['title']:<40} borrowed {row['count']} time(s)")
    pause()


def stats_charts_flow():
    print_section("Generate statistical charts")
    paths = stats_service.generate_charts()
    if not paths:
        print("  No chart was generated (no circulation data or a chart error occurred).")
    for path in paths:
        print(f"  Saved: {path}")
    pause()


def build_statistics_menu():
    return Menu(
        "SYSTEM STATISTICS",
        [
            MenuItem("1", "s", "System summary", stats_summary_flow),
            MenuItem("2", "w", "Low-stock books", stats_low_stock_flow),
            MenuItem("3", "f", "Circulation frequency", stats_frequency_flow),
            MenuItem("4", "g", "Generate charts (PNG)", stats_charts_flow),
        ],
        footer_label="Back to administrator menu",
        help_func=show_help_menu,
    )


# ---------------------------------------------------------------- data management

def export_users_flow():
    print_section("Export users (CSV or JSON; passwords are not exported)")
    fmt = ask("Format [csv/json] (Enter = csv): ", optional=True) or "csv"
    ok, message = import_export_service.export_users(fmt=fmt)
    print_result(ok, message)
    pause()


def export_books_flow():
    print_section("Export books (JSON or CSV)")
    fmt = ask("Format [json/csv] (Enter = json): ", optional=True) or "json"
    ok, message = import_export_service.export_books(fmt=fmt)
    print_result(ok, message)
    pause()


def import_users_flow():
    print_section("Import users (JSON or CSV file)")
    path = ask("Path to the file (! to cancel): ")
    ok, message = import_export_service.import_users(path)
    print_result(ok, message)
    pause()


def import_books_flow():
    print_section("Import books (JSON or CSV file)")
    path = ask("Path to the file (! to cancel): ")
    ok, message = import_export_service.import_books(path)
    print_result(ok, message)
    pause()


def backup_now_flow():
    print_section("Back up the database")
    path = backup_service.create_backup()
    print_result(path is not None, f"Backup saved to {path}" if path else "Backup failed; see logs.")
    pause()


def backup_list_flow():
    print_section("Available backups")
    backups = backup_service.list_backups()
    if not backups:
        print("  No backups found in data/backup.")
    for path in backups:
        print(f"  {path}")
    pause()


def backup_restore_flow():
    print_section("Restore the database from a backup")
    backups = backup_service.list_backups()
    for index, path in enumerate(backups, start=1):
        print(f"  [{index}] {path}")
    path = ask("Backup file path or list number (! to cancel): ")
    if path.isdigit() and 1 <= int(path) <= len(backups):
        path = backups[int(path) - 1]
    if not confirm("Restore now? Current data will be replaced (a safety backup is made first)."):
        print("  Restore cancelled.")
        pause()
        return
    ok = backup_service.restore_backup(path)
    print_result(ok, "Database restored successfully." if ok else "Restore failed; check the path and logs.")
    pause()


def chart_cleanup_flow():
    print_section("Clean up old chart files")
    removed = chart_generator.cleanup_old_charts(days=30)
    print_result(True, f"Removed {removed} chart file(s) older than 30 days.")
    pause()


def build_data_menu():
    return Menu(
        "DATA MANAGEMENT",
        [
            MenuItem("1", "e", "Export users", export_users_flow),
            MenuItem("2", "b", "Export books", export_books_flow),
            MenuItem("3", "i", "Import users", import_users_flow),
            MenuItem("4", "k", "Import books", import_books_flow),
            MenuItem("5", "p", "Back up database now", backup_now_flow),
            MenuItem("6", "l", "List backups", backup_list_flow),
            MenuItem("7", "r", "Restore from backup", backup_restore_flow),
            MenuItem("8", "c", "Clean up old chart files", chart_cleanup_flow),
        ],
        footer_label="Back to administrator menu",
        help_func=show_help_menu,
    )


# ---------------------------------------------------------------- administrator main menu

def build_admin_menu():
    return Menu(
        "ADMINISTRATOR MENU",
        [
            MenuItem("1", "u", "User management", lambda: build_user_management_menu().show()),
            MenuItem("2", "k", "Book management", lambda: build_book_management_menu().show()),
            MenuItem("3", "c", "Circulation management", lambda: build_circulation_menu().show()),
            MenuItem("4", "s", "System statistics", lambda: build_statistics_menu().show()),
            MenuItem("5", "d", "Data management", lambda: build_data_menu().show()),
            MenuItem("6", "r", "Regular user functions", lambda: show_user_menu()),
            MenuItem("7", "x", "Exit system", lambda: "exit"),
        ],
        footer_label="Logout (back to main menu)",
        help_func=show_help_menu,
    )


def show_admin_menu():
    return build_admin_menu().show()
