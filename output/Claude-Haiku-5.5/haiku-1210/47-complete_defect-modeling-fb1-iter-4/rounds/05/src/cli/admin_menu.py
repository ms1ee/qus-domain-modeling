"""Administrator menus: users, books, circulation, statistics and data management."""
from cli.console import (ask_password, ask_text, collect_fields, confirm, pause, print_error,
                         print_info, print_success, read_input, report)
from cli.display import (print_book_detail, print_books_table, print_frequency, print_history,
                         print_loans, print_low_stock, print_reservations, print_summary,
                         print_user_detail, print_users_table)
from cli.menu import Menu, MenuItem
from cli.user_menu import (book_status_flow, register_user_flow, run_user_menu,
                           search_books_flow)
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_transfer_service import data_transfer_service
from services.statistics_service import statistics_service
from services.user_service import user_service
from config.settings import LOW_STOCK_THRESHOLD
from utils.validators import validator


def require_admin():
    user = auth_service.current_user
    if user is None or not user.is_admin_user:
        print_error("Access denied: administrator privileges are required.")
        pause()
        return False
    return True


# ---------------------------------------------------------------- user management
def list_users_flow():
    if not require_admin():
        return
    print_users_table(user_service.get_all_users())
    pause()


def view_user_flow():
    if not require_admin():
        return
    student_id = ask_text("Student ID", validator.validate_student_id)
    if student_id is None:
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        report(False, "User not found.")
        return
    print_user_detail(user)
    pause()


def update_user_flow():
    if not require_admin():
        return
    student_id = ask_text("Student ID of the user to update", validator.validate_student_id)
    if student_id is None:
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        report(False, "User not found.")
        return
    print_user_detail(user)
    values = collect_fields([
        ("New name (press Enter to keep)", validator.validate_name, True),
        ("New contact (press Enter to keep)", validator.validate_tel, True),
    ])
    if values is None:
        return
    new_password = ask_password("New password (press Enter to keep)", validate=True, allow_empty=True)
    name, tel = values
    kwargs = {}
    if name:
        kwargs["name"] = name
    if tel:
        kwargs["tel"] = tel
    if new_password:
        kwargs["password"] = new_password
    if not kwargs:
        print_info("Nothing to update.")
        pause()
        return
    ok, message = user_service.update_user(student_id, **kwargs)
    report(ok, message)


def change_role_flow():
    if not require_admin():
        return
    student_id = ask_text("Student ID", validator.validate_student_id)
    if student_id is None:
        return
    role = ask_text("New role (1 = administrator, 0 = regular user)", validator.validate_role)
    if role is None:
        return
    target = "administrator" if role == "1" else "regular user"
    if not confirm(f"Change the role of '{student_id}' to {target}?"):
        print_info("Operation cancelled.")
        pause()
        return
    ok, message = user_service.set_user_role(student_id, role == "1")
    report(ok, message)


def delete_user_flow():
    if not require_admin():
        return
    student_id = ask_text("Student ID of the user to delete", validator.validate_student_id)
    if student_id is None:
        return
    if user_service.get_user_by_id(student_id) is None:
        report(False, "User not found.")
        return
    if not confirm(f"Permanently delete user '{student_id}' and their circulation history?"):
        print_info("Deletion cancelled.")
        pause()
        return
    ok, message = user_service.delete_user(student_id)
    report(ok, message)


def run_user_management():
    if not require_admin():
        return
    Menu("User Management", [
        MenuItem("1", "l", "List all users", list_users_flow),
        MenuItem("2", "v", "View user details", view_user_flow),
        MenuItem("3", "e", "Update user information", update_user_flow),
        MenuItem("4", "p", "Change user role (permission)", change_role_flow),
        MenuItem("5", "d", "Delete user", delete_user_flow),
        MenuItem("6", "n", "Register a new user", register_user_flow),
    ], back_label="Back").run()


# ---------------------------------------------------------------- book management
def add_book_flow():
    if not require_admin():
        return
    values = collect_fields([
        ("Book title (1-30 characters)", validator.validate_book_name, False),
        ("Book ID (ISBN recommended, max 30)", validator.validate_book_id, False),
        ("Author (1-20 characters)", validator.validate_author, False),
        ("Category (optional, max 10)", validator.validate_category, True),
        ("Publisher (optional, max 30)", validator.validate_publisher, True),
        ("Publication date YYYY-MM-DD (optional)", validator.validate_date, True),
        ("Stock quantity (non-negative integer)", validator.validate_stock, False),
    ])
    if values is None:
        return
    title, book_id, author, category, publisher, publish_date, stock = values
    ok, message = book_service.add_book(title, book_id, author, category or None,
                                        publisher or None, publish_date or None, int(stock))
    report(ok, message)


def update_book_flow():
    if not require_admin():
        return
    book_id = ask_text("Book ID to update", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        report(False, "Book not found.")
        return
    print_book_detail(book, book_service.get_circulation_status(book_id))
    values = collect_fields([
        ("New title (press Enter to keep)", validator.validate_book_name, True),
        ("New author (press Enter to keep)", validator.validate_author, True),
        ("New category (press Enter to keep)", validator.validate_category, True),
        ("New publisher (press Enter to keep)", validator.validate_publisher, True),
        ("New publication date (press Enter to keep)", validator.validate_date, True),
        ("New stock quantity (press Enter to keep)", validator.validate_stock, True),
    ])
    if values is None:
        return
    keys = ["book_name", "auth", "category", "publisher", "publish_time", "num_storage"]
    kwargs = {key: value for key, value in zip(keys, values) if value}
    if "num_storage" in kwargs:
        kwargs["num_storage"] = int(kwargs["num_storage"])
    if not kwargs:
        print_info("Nothing to update.")
        pause()
        return
    ok, message = book_service.update_book(book_id, **kwargs)
    report(ok, message)


def delete_book_flow():
    if not require_admin():
        return
    book_id = ask_text("Book ID to delete", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        report(False, "Book not found.")
        return
    if not confirm(f"Permanently delete book '{book.book_name}' ({book_id})?"):
        print_info("Deletion cancelled.")
        pause()
        return
    ok, message = book_service.delete_book(book_id)
    report(ok, message)


def list_books_flow():
    if not require_admin():
        return
    print_books_table(book_service.get_all_books())
    pause()


def run_book_management():
    if not require_admin():
        return
    Menu("Book Management", [
        MenuItem("1", "a", "Add a book", add_book_flow),
        MenuItem("2", "u", "Update book information", update_book_flow),
        MenuItem("3", "d", "Delete a book", delete_book_flow),
        MenuItem("4", "s", "Search books", search_books_flow),
        MenuItem("5", "l", "List all books", list_books_flow),
        MenuItem("6", "v", "View book status and circulation", book_status_flow),
    ], back_label="Back").run()


# ---------------------------------------------------------------- circulation management
def active_loans_flow():
    if not require_admin():
        return
    print_loans(borrow_service.list_active_loans())
    pause()


def reservation_queue_flow():
    if not require_admin():
        return
    print_reservations(borrow_service.list_reservations())
    pause()


def borrow_on_behalf_flow():
    if not require_admin():
        return
    student_id = ask_text("Student ID", validator.validate_student_id)
    if student_id is None:
        return
    book_id = ask_text("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.borrow_book(student_id, book_id)
    report(ok, message)


def return_on_behalf_flow():
    if not require_admin():
        return
    student_id = ask_text("Student ID", validator.validate_student_id)
    if student_id is None:
        return
    book_id = ask_text("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.return_book(student_id, book_id)
    report(ok, message)


def user_history_flow():
    if not require_admin():
        return
    student_id = ask_text("Student ID", validator.validate_student_id)
    if student_id is None:
        return
    print_history(borrow_service.get_user_history(student_id))
    pause()


def run_circulation_management():
    if not require_admin():
        return
    Menu("Circulation Management", [
        MenuItem("1", "a", "View active loans (with overdue status)", active_loans_flow),
        MenuItem("2", "w", "View reservation queue", reservation_queue_flow),
        MenuItem("3", "b", "Borrow a book for a user", borrow_on_behalf_flow),
        MenuItem("4", "r", "Return a book for a user", return_on_behalf_flow),
        MenuItem("5", "h", "View a user's circulation history", user_history_flow),
    ], back_label="Back").run()


# ---------------------------------------------------------------- statistics
def summary_flow():
    if not require_admin():
        return
    print_summary(statistics_service.get_summary())
    pause()


def low_stock_flow():
    if not require_admin():
        return
    print_low_stock(statistics_service.get_low_stock_books(LOW_STOCK_THRESHOLD), LOW_STOCK_THRESHOLD)
    pause()


def frequency_flow():
    if not require_admin():
        return
    rows = statistics_service.get_circulation_frequency()
    print("Circulation frequency (most circulated first):")
    print_frequency(rows)
    pause()


def charts_flow():
    if not require_admin():
        return
    paths = statistics_service.generate_charts()
    if not paths:
        report(False, "No circulation data is available for charts yet, or chart generation failed.")
        return
    for path in paths:
        print_success(f"Chart saved: {path}")
    pause()


def run_statistics():
    if not require_admin():
        return
    Menu("System Statistics", [
        MenuItem("1", "s", "Summary (books, users, loans, reservations)", summary_flow),
        MenuItem("2", "l", "Low stock books (stock below 3)", low_stock_flow),
        MenuItem("3", "f", "Circulation frequency ranking", frequency_flow),
        MenuItem("4", "c", "Generate statistical charts (PNG)", charts_flow),
    ], back_label="Back").run()


# ---------------------------------------------------------------- data export, import and backup
def export_users_flow():
    if not require_admin():
        return
    path = data_transfer_service.export_users_csv()
    report(path is not None, f"Users exported to {path}" if path else
           "User export failed. Check file permissions and logs/system.log.")


def export_books_flow():
    if not require_admin():
        return
    path = data_transfer_service.export_books_json()
    report(path is not None, f"Books exported to {path}" if path else
           "Book export failed. Check file permissions and logs/system.log.")


def import_books_flow():
    if not require_admin():
        return
    path = ask_text("Path to a JSON or CSV file with books", validator.validate_file_path)
    if path is None:
        return
    ok, message = data_transfer_service.import_books_file(path)
    report(ok, message)


def import_users_flow():
    if not require_admin():
        return
    path = ask_text("Path to a JSON or CSV file with users", validator.validate_file_path)
    if path is None:
        return
    ok, message = data_transfer_service.import_users_file(path)
    report(ok, message)


def backup_flow():
    if not require_admin():
        return
    path = backup_service.backup_database()
    report(path is not None, f"Backup saved to {path}" if path else
           "Backup failed. See logs/system.log for details.")


def restore_flow():
    if not require_admin():
        return
    backups = backup_service.list_backups()
    if backups:
        print("Available backups:")
        for index, path in enumerate(backups, start=1):
            print(f"  [{index}] {path}")
    else:
        print_info("No backup files found in data/backup.")
    selection = ask_text("Enter a backup number or full file path", validator.validate_file_path)
    if selection is None:
        return
    if selection.isdigit() and backups and 1 <= int(selection) <= len(backups):
        path = backups[int(selection) - 1]
    else:
        path = selection
    if not confirm("Restoring overwrites the current database (a safety backup is made first). Continue?"):
        print_info("Restore cancelled.")
        pause()
        return
    ok = backup_service.restore_database(path)
    report(ok, "Database restored successfully." if ok else
           "Restore failed: the file is missing, invalid or not accessible. See logs/system.log.")


def run_data_management():
    if not require_admin():
        return
    Menu("Data Export, Import and Backup", [
        MenuItem("1", "e", "Export users (CSV)", export_users_flow),
        MenuItem("2", "o", "Export books (JSON)", export_books_flow),
        MenuItem("3", "i", "Import books (JSON or CSV)", import_books_flow),
        MenuItem("4", "m", "Import users (JSON or CSV)", import_users_flow),
        MenuItem("5", "b", "Back up database now", backup_flow),
        MenuItem("6", "r", "Restore database from backup", restore_flow),
    ], back_label="Back").run()


# ---------------------------------------------------------------- administrator main menu
def run_admin_menu():
    if not require_admin():
        return
    user = auth_service.current_user
    Menu(f"Administrator Menu - {user.name} ({user.student_id})", [
        MenuItem("1", "u", "User management", run_user_management),
        MenuItem("2", "k", "Book management", run_book_management),
        MenuItem("3", "c", "Circulation management", run_circulation_management),
        MenuItem("4", "s", "System statistics", run_statistics),
        MenuItem("5", "e", "Data export, import and backup", run_data_management),
        MenuItem("6", "p", "Regular user functions", lambda: run_user_menu(back_label="Back")),
    ], back_label="Logout", help_text=(
        "Administrator menu help:\n"
        "  - User management: list, view, update, change role, delete, register users.\n"
        "  - Book management: add, update, delete, search and view books.\n"
        "  - Circulation management: loans, reservation queue, borrow/return on behalf of users.\n"
        "  - System statistics: summary, low stock, circulation ranking and PNG charts.\n"
        "  - Data: export users (CSV) and books (JSON), import data, back up and restore.\n"
        "  - Shortcut letters are shown in brackets; 0 or q logs out.")).run()
