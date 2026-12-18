"""Administrator menu: user management, book management, circulation, statistics and data."""
import os

from cli.console import (
    ask_optional,
    ask_optional_update,
    confirm,
    pause,
    print_table,
    prompt_password,
    prompt_valid,
    read_line,
)
from cli.menu import MenuOption, run_menu
from cli.user_menu import print_books, run_user_menu, search_books_action, book_status_action
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_service import data_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.backup import backup_manager
from utils.validators import validator


def _require_admin():
    if not auth_service.is_admin():
        print("  Administrator permission required.")
        return False
    return True


def _guard(func):
    """Wrap an admin action so that it checks administrator permission first."""
    def wrapper():
        if not _require_admin():
            return None
        return func()
    return wrapper


# ----- User management -------------------------------------------------------

def list_users():
    users = user_service.get_all_users()
    if users is None:
        print("  Could not load users due to a database error.")
        return
    print_table(["Student ID", "Name", "Role", "Contact", "Created"],
                [[u.student_id, u.name, "Admin" if u.admin else "User", u.tel or "-", u.create_time or "-"]
                 for u in users])


def add_user():
    sid = prompt_valid("  Student ID", validator.validate_student_id)
    if sid is None:
        return
    name = prompt_valid("  Name", validator.validate_name)
    if name is None:
        return
    password = prompt_password("  Initial password")
    if password is None:
        return
    ok, msg = validator.validate_password(password)
    if not ok:
        print(f"  Invalid input: {msg}")
        return
    tel = ask_optional("  Contact", validator.validate_tel)
    is_admin = confirm("  Grant administrator rights?")
    _, message = user_service.add_user(sid, name, password, tel or None, is_admin)
    print(f"  {message}")


def update_user():
    sid = prompt_valid("  Student ID to update", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
        return
    print(f"  Current: {user.name} | contact: {user.tel or '-'}")
    name = ask_optional_update("  New name", validator.validate_name, allow_clear=False)
    tel = ask_optional_update("  New contact", validator.validate_tel)
    password = None
    if confirm("  Change password?"):
        password = prompt_password("  New password")
        if password is None:
            return
    _, message = user_service.update_user(sid, name=name, password=password, tel=tel)
    print(f"  {message}")


def delete_user():
    sid = prompt_valid("  Student ID to delete", validator.validate_student_id)
    if sid is None:
        return
    if auth_service.current_user and sid == auth_service.current_user.student_id:
        print("  You cannot delete the account you are logged in with.")
        return
    if not confirm(f"  Permanently delete user '{sid}' and their circulation records?"):
        print("  Deletion cancelled.")
        return
    _, message = user_service.delete_user(sid)
    print(f"  {message}")


def set_permission():
    sid = prompt_valid("  Student ID", validator.validate_student_id)
    if sid is None:
        return
    make_admin = confirm(f"  Grant administrator rights to '{sid}'? (No = regular user)")
    _, message = user_service.set_user_role(sid, make_admin)
    print(f"  {message}")


def user_management_menu():
    options = [
        MenuOption("l", "List all users", _guard(list_users)),
        MenuOption("a", "Add user", _guard(add_user)),
        MenuOption("u", "Update user", _guard(update_user)),
        MenuOption("d", "Delete user (confirm)", _guard(delete_user)),
        MenuOption("p", "Set user permission level", _guard(set_permission)),
    ]
    return run_menu("User Management", options)


# ----- Book management -------------------------------------------------------

def add_book():
    title = prompt_valid("  Book title", validator.validate_book_title)
    if title is None:
        return
    bid = prompt_valid("  Book ID", validator.validate_book_id)
    if bid is None:
        return
    author = prompt_valid("  Author", validator.validate_author)
    if author is None:
        return
    category = ask_optional("  Category", validator.validate_category)
    publisher = ask_optional("  Publisher", validator.validate_publisher)
    publish_time = ask_optional("  Publication date (YYYY-MM-DD)", validator.validate_date)
    stock = prompt_valid("  Stock quantity", validator.validate_non_negative_int)
    if stock is None:
        return
    _, message = book_service.add_book(title, bid, author, category or None, publisher or None,
                                       publish_time or None, stock)
    print(f"  {message}")


def update_book():
    bid = prompt_valid("  Book ID to update", validator.validate_book_id)
    if bid is None:
        return
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  Book not found.")
        return
    print(f"  Current: {book.book_name} | {book.auth} | stock {book.num_storage} | available {book.num_can_borrow}")
    title = ask_optional_update("  New title", validator.validate_book_title, allow_clear=False)
    author = ask_optional_update("  New author", validator.validate_author, allow_clear=False)
    category = ask_optional_update("  New category", validator.validate_category)
    publisher = ask_optional_update("  New publisher", validator.validate_publisher)
    publish_time = ask_optional_update("  New publication date", validator.validate_date)
    stock = ask_optional_update("  New stock quantity", validator.validate_non_negative_int, allow_clear=False)
    _, message = book_service.update_book(bid, book_name=title, auth=author, category=category,
                                          publisher=publisher, publish_time=publish_time, num_storage=stock)
    print(f"  {message}")


def delete_book():
    bid = prompt_valid("  Book ID to delete", validator.validate_book_id)
    if bid is None:
        return
    if not confirm(f"  Permanently delete book '{bid}' and its circulation history?"):
        print("  Deletion cancelled.")
        return
    _, message = book_service.delete_book(bid)
    print(f"  {message}")


def list_books():
    books = book_service.get_all_books()
    if books is None:
        print("  Could not load books due to a database error.")
        return
    print_books(books)


def book_management_menu():
    options = [
        MenuOption("l", "List all books", _guard(list_books)),
        MenuOption("a", "Add book", _guard(add_book)),
        MenuOption("u", "Update book", _guard(update_book)),
        MenuOption("d", "Delete book (confirm)", _guard(delete_book)),
        MenuOption("s", "Search books", _guard(search_books_action)),
        MenuOption("t", "Book status / circulation", _guard(book_status_action)),
    ]
    return run_menu("Book Management", options)


# ----- Circulation management ------------------------------------------------

def list_loans():
    loans = borrow_service.get_all_active_loans()
    if loans is None:
        print("  Could not load loans due to a database error.")
        return
    print_table(["Student ID", "Name", "Book ID", "Title", "Borrowed on"],
                [[r["StudentId"], r["Name"], r["BookId"], r["BookName"], r["BorrowTime"]] for r in loans])


def list_reservations():
    rows = borrow_service.get_all_reservations()
    if rows is None:
        print("  Could not load reservations due to a database error.")
        return
    print_table(["Book ID", "Title", "Position", "Student ID", "Name"],
                [[r["BookId"], r["BookName"], r["BookingState"], r["StudentId"], r["Name"]] for r in rows])


def return_on_behalf():
    sid = prompt_valid("  Student ID", validator.validate_student_id)
    if sid is None:
        return
    bid = prompt_valid("  Book ID", validator.validate_book_id)
    if bid is None:
        return
    _, message = borrow_service.return_book(sid, bid)
    print(f"  {message}")


def circulation_menu():
    options = [
        MenuOption("l", "List active loans", _guard(list_loans)),
        MenuOption("q", "View reservation queues", _guard(list_reservations)),
        MenuOption("r", "Process return for a user", _guard(return_on_behalf)),
    ]
    return run_menu("Circulation Management", options)


# ----- Statistics ------------------------------------------------------------

def show_statistics():
    summary = stats_service.get_summary()
    if summary is None:
        print("  Could not compute statistics due to a database error.")
        return
    print(f"  Total books      : {summary['total_books']}")
    print(f"  Total users      : {summary['total_users']}")
    print(f"  Current loans    : {summary['active_loans']}")
    print(f"  Reservations     : {summary['reservations']}")
    print(f"  Total copies     : {summary['total_copies']}")
    print(f"  Available copies : {summary['available_copies']}")
    print("\n  Books with insufficient stock (fewer than 3 copies):")
    print_table(["Book ID", "Title", "Stock"],
                [[r["BookId"], r["BookName"], r["NumStorage"]] for r in summary["low_stock"]])
    print("\n  Circulation frequency (most circulated first):")
    print_table(["Book ID", "Title", "Times circulated"],
                [[r["BookId"], r["BookName"], r["times"]] for r in summary["circulation"]])


def generate_charts():
    paths = stats_service.generate_charts()
    if not paths:
        print("  No charts were generated (no data or a chart error occurred).")
        return
    for path in paths:
        print(f"  Chart saved: {path}")


def statistics_menu():
    options = [
        MenuOption("s", "Show system statistics", _guard(show_statistics)),
        MenuOption("c", "Generate statistical charts", _guard(generate_charts)),
    ]
    return run_menu("System Statistics", options)


# ----- Data import/export and backup -----------------------------------------

def _ask_path(prompt):
    raw = read_line(f"  {prompt} (0 to cancel): ")
    if raw == "0" or raw == "":
        return None
    return raw.strip('"').strip("'")


def export_users():
    path = data_service.export_users_csv()
    print(f"  Users exported to {path}" if path else "  Export failed. See the log for details.")


def export_books():
    path = data_service.export_books_json()
    print(f"  Books exported to {path}" if path else "  Export failed. See the log for details.")


def import_users():
    path = _ask_path("Path to user file (.json or .csv)")
    if path is None:
        return
    _, message = data_service.import_users(path)
    print(f"  {message}")


def import_books():
    path = _ask_path("Path to book file (.json or .csv)")
    if path is None:
        return
    _, message = data_service.import_books(path)
    print(f"  {message}")


def backup_now():
    path = backup_manager.backup_database()
    print(f"  Backup created: {path}" if path else "  Backup failed. See the log for details.")


def restore_backup():
    backups = backup_manager.list_backups()
    if not backups:
        print(f"  No backup files found in data/backup. You may also type a path to a backup file.")
    else:
        for index, path in enumerate(backups, start=1):
            print(f"  [{index}] {os.path.basename(path)}")
    raw = read_line("  Select a backup number or enter a path (0 to cancel): ")
    if raw in ("", "0"):
        return
    path = None
    if raw.isdigit() and 1 <= int(raw) <= len(backups):
        path = backups[int(raw) - 1]
    else:
        path = raw.strip('"').strip("'")
    if not confirm("  Restoring overwrites the current database. Continue?"):
        print("  Restore cancelled.")
        return
    if backup_manager.restore_database(path):
        print("  Database restored successfully.")
    else:
        print("  Restore failed. The file may be missing or not a valid backup.")


def list_backups():
    backups = backup_manager.list_backups()
    print_table(["Backup file"], [[os.path.basename(p)] for p in backups])


def data_menu():
    options = [
        MenuOption("u", "Export users (CSV)", _guard(export_users)),
        MenuOption("b", "Export books (JSON)", _guard(export_books)),
        MenuOption("i", "Import users (JSON/CSV)", _guard(import_users)),
        MenuOption("k", "Import books (JSON/CSV)", _guard(import_books)),
        MenuOption("c", "Backup database now", _guard(backup_now)),
        MenuOption("r", "Restore database from backup", _guard(restore_backup)),
        MenuOption("l", "List backup files", _guard(list_backups)),
    ]
    return run_menu("Data Import/Export and Backup", options)


# ----- Administrator root menu -----------------------------------------------

def run_admin_menu():
    options = [
        MenuOption("u", "User management", user_management_menu),
        MenuOption("k", "Book management", book_management_menu),
        MenuOption("c", "Circulation management", circulation_menu),
        MenuOption("s", "System statistics and charts", statistics_menu),
        MenuOption("d", "Data import/export and backup", data_menu),
        MenuOption("m", "Regular user functions", run_user_menu),
    ]
    return run_menu(f"Administrator Menu - {auth_service.current_user.name}", options)
