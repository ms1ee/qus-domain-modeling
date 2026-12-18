"""Administrator menus: user, book, circulation, statistics and data management."""
import os

from cli.common import ask_change, ask_new_password, ask_valid, confirm, print_table, read_input, run_menu
from cli.help_info import show_help_overview
from cli.user_menu import run_user_menu
from cli.views import (collect_new_user, print_book_detail, print_book_table, print_user_table,
                       search_books_interactive, show_book_status_interactive, show_user_records)
from config.settings import FILE_PATHS, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.validators import validator


def _admin_only(func):
    """Decorator: verify administrator permission before running a menu action."""
    def wrapper(*args, **kwargs):
        if not auth_service.is_admin():
            print("Permission denied: administrator privileges are required.")
            return None
        return func(*args, **kwargs)
    wrapper.__name__ = func.__name__
    return wrapper


def _own_id():
    return auth_service.current_user["StudentId"]


# ---------------- User management ----------------

def list_users_action():
    print_user_table(user_service.get_all_users())


def view_user_action():
    sid = ask_valid("Student ID", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        return
    print(f"  Name: {user['Name']} | Role: {'Administrator' if user['IsAdmin'] == 1 else 'Regular'} | "
          f"Contact: {user['tel'] or '-'} | Created: {user['CreateTime']}")
    show_user_records(sid)


def add_user_action():
    fields = collect_new_user()
    if fields is None:
        return
    ok, msg = user_service.register_user(*fields)
    print(msg)


def edit_user_action():
    sid = ask_valid("Student ID to edit", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        return
    print(f"  Current name: {user['Name']} | Contact: {user['tel'] or '-'}")
    changed_name, name = ask_change("New name", validator.validate_name)
    password = None
    if confirm("Change the password?"):
        password = ask_new_password()
        if password is None:
            print("Edit cancelled.")
            return
    changed_tel, tel = ask_change("New contact", validator.validate_tel, allow_clear=True)
    new_tel = None
    if changed_tel:
        new_tel = "" if tel is None else tel
    ok, msg = user_service.update_user(sid, name=name if changed_name else None,
                                       password=password, tel=new_tel)
    print(msg)


def delete_user_action():
    sid = ask_valid("Student ID to delete", validator.validate_student_id)
    if sid is None:
        return
    if sid == _own_id():
        print("You cannot delete the account you are logged in with.")
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        return
    if not confirm(f"Delete user {sid} ({user['Name']})? This cannot be undone."):
        print("Deletion cancelled.")
        return
    ok, msg = user_service.delete_user(sid)
    print(msg)


def change_role_action():
    sid = ask_valid("Student ID", validator.validate_student_id)
    if sid is None:
        return
    if sid == _own_id():
        print("You cannot change your own role.")
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        return
    make_admin = user["IsAdmin"] != 1
    target = "administrator" if make_admin else "regular user"
    if not confirm(f"Change {sid} to {target}?"):
        print("Role change cancelled.")
        return
    ok, msg = user_service.set_admin_flag(sid, make_admin)
    print(msg)


@_admin_only
def run_user_management():
    options = [
        ("1", "l", "List all users"),
        ("2", "v", "View user details and records"),
        ("3", "a", "Register new user"),
        ("4", "e", "Edit user information"),
        ("5", "x", "Delete user"),
        ("6", "p", "Change user role (admin / regular)"),
        ("0", "", "Back"),
    ]
    handlers = {"1": list_users_action, "2": view_user_action, "3": add_user_action,
                "4": edit_user_action, "5": delete_user_action, "6": change_role_action}
    run_menu("Main > Administrator > User Management", options, handlers, help_func=show_help_overview)


# ---------------- Book management ----------------

def add_book_action():
    print("\n-- Add a new book --")
    title = ask_valid("Title (1-30 characters)", validator.validate_book_name)
    if title is None:
        return
    book_id = ask_valid("Book ID (1-30 letters/digits/hyphens)", validator.validate_book_id)
    if book_id is None:
        return
    author = ask_valid("Author (1-20 characters)", validator.validate_author)
    if author is None:
        return
    category = ask_valid("Category (optional, max 10)", validator.validate_category, optional=True)
    if category is None:
        return
    publisher = ask_valid("Publisher (optional, max 30)", validator.validate_publisher, optional=True)
    if publisher is None:
        return
    publish_time = ask_valid("Publication date YYYY-MM-DD (optional)", validator.validate_date, optional=True)
    if publish_time is None:
        return
    stock = ask_valid("Stock quantity (non-negative integer)", validator.validate_non_negative_int)
    if stock is None:
        return
    ok, msg = book_service.add_book(title, book_id, author, category or None, publisher or None,
                                    publish_time or None, int(stock))
    print(msg)


def search_books_action():
    search_books_interactive()


def edit_book_action():
    bid = ask_valid("Book ID to edit", validator.validate_book_id)
    if bid is None:
        return
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("Book not found.")
        return
    print_book_detail(book)
    fields = [
        ("book_name", "New title", validator.validate_book_name, False),
        ("auth", "New author", validator.validate_author, False),
        ("category", "New category", validator.validate_category, True),
        ("publisher", "New publisher", validator.validate_publisher, True),
        ("publish_time", "New publication date (YYYY-MM-DD)", validator.validate_date, True),
        ("num_storage", "New stock quantity", validator.validate_non_negative_int, False),
    ]
    changes = {}
    for key, label, check, allow_clear in fields:
        changed, value = ask_change(label, check, allow_clear)
        if changed:
            changes[key] = value
    if not changes:
        print("No changes entered.")
        return
    ok, msg = book_service.update_book(bid, **changes)
    print(msg)


def delete_book_action():
    bid = ask_valid("Book ID to delete", validator.validate_book_id)
    if bid is None:
        return
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("Book not found.")
        return
    print_book_detail(book)
    if not confirm(f"Delete book '{book['BookName']}' ({bid})? This cannot be undone."):
        print("Deletion cancelled.")
        return
    ok, msg = book_service.delete_book(bid)
    print(msg)


def list_books_action():
    print_book_table(book_service.get_all_books())


@_admin_only
def run_book_management():
    options = [
        ("1", "a", "Add new book"),
        ("2", "s", "Search books"),
        ("3", "d", "View book status and circulation"),
        ("4", "e", "Edit book"),
        ("5", "x", "Delete book"),
        ("6", "l", "List all books"),
        ("0", "", "Back"),
    ]
    handlers = {"1": add_book_action, "2": search_books_action, "3": show_book_status_interactive,
                "4": edit_book_action, "5": delete_book_action, "6": list_books_action}
    run_menu("Main > Administrator > Book Management", options, handlers, help_func=show_help_overview)


# ---------------- Circulation management ----------------

def _ask_student_and_book():
    sid = ask_valid("Student ID (or /cancel)", validator.validate_student_id)
    if sid is None:
        return None, None
    bid = ask_valid("Book ID (or /cancel)", validator.validate_book_id)
    if bid is None:
        return None, None
    return sid, bid


def admin_borrow_action():
    sid, bid = _ask_student_and_book()
    if sid is None:
        return
    ok, msg = borrow_service.borrow_book(sid, bid)
    print(msg)


def admin_return_action():
    sid, bid = _ask_student_and_book()
    if sid is None:
        return
    ok, msg = borrow_service.return_book(sid, bid)
    print(msg)


def admin_reserve_action():
    sid, bid = _ask_student_and_book()
    if sid is None:
        return
    ok, msg = borrow_service.reserve_book(sid, bid)
    print(msg)


def admin_records_action():
    sid = ask_valid("Student ID (or /cancel)", validator.validate_student_id)
    if sid is None:
        return
    show_user_records(sid)


def active_loans_action():
    loans = borrow_service.get_all_active_loans()
    print_table(["Student ID", "Name", "Book ID", "Title", "Borrowed"],
                [[l["StudentId"], l["UserName"] or "-", l["BookId"], l["BookName"], l["BorrowTime"]]
                 for l in loans])


@_admin_only
def run_circulation_management():
    options = [
        ("1", "b", "Borrow book for a student"),
        ("2", "r", "Return book for a student"),
        ("3", "v", "Reserve book for a student"),
        ("4", "m", "View a student's records"),
        ("5", "a", "List all active loans"),
        ("0", "", "Back"),
    ]
    handlers = {"1": admin_borrow_action, "2": admin_return_action, "3": admin_reserve_action,
                "4": admin_records_action, "5": active_loans_action}
    run_menu("Main > Administrator > Circulation Management", options, handlers, help_func=show_help_overview)


# ---------------- Statistics ----------------

def overview_action():
    for label, value in stats_service.get_overview().items():
        print(f"  {label:<40}: {value}")


def low_stock_action():
    books = stats_service.get_low_stock_books()
    print(f"Books with fewer than {LOW_STOCK_THRESHOLD} copies:")
    print_table(["Book ID", "Title", "Current stock"],
                [[b["BookId"], b["BookName"], b["NumStorage"]] for b in books])


def frequency_action():
    rows = stats_service.get_circulation_frequency()
    print_table(["Book ID", "Title", "Times circulated"],
                [[r["BookId"], r["BookName"], r["Times"]] for r in rows])


def charts_action():
    paths = chart_generator.generate_all_charts()
    if not paths:
        print("No charts were generated.")
    for path in paths:
        print(f"Chart saved: {path}")


@_admin_only
def run_statistics():
    options = [
        ("1", "o", "System overview"),
        ("2", "l", "Low-stock books"),
        ("3", "f", "Circulation frequency ranking"),
        ("4", "c", "Generate statistical charts (PNG)"),
        ("0", "", "Back"),
    ]
    handlers = {"1": overview_action, "2": low_stock_action, "3": frequency_action, "4": charts_action}
    run_menu("Main > Administrator > System Statistics", options, handlers, help_func=show_help_overview)


# ---------------- Data management ----------------

def export_users_action():
    path = data_io_service.export_users_csv()
    print(f"Users exported to: {path}" if path else "User export failed.")


def export_books_action():
    path = data_io_service.export_books_json()
    print(f"Books exported to: {path}" if path else "Book export failed.")


def import_users_action():
    path = read_input("Path to user file (.json or .csv): ")
    if path:
        data_io_service.import_users(path)


def import_books_action():
    path = read_input("Path to book file (.json or .csv): ")
    if path:
        data_io_service.import_books(path)


def backup_now_action():
    path = backup_service.backup_database()
    print(f"Backup created: {path}" if path else "Backup failed.")


def restore_action():
    backups = backup_service.list_backups()
    if backups:
        print("Available backups:")
        for index, path in enumerate(backups, start=1):
            print(f"  {index}. {os.path.basename(path)}")
    choice = read_input("Enter backup number or full file path (blank to cancel): ")
    if not choice:
        return
    path = backups[int(choice) - 1] if choice.isdigit() and 0 < int(choice) <= len(backups) else choice
    if not confirm("Restoring replaces the current database (a safety backup is made first). Continue?"):
        print("Restore cancelled.")
        return
    if backup_service.restore_database(path):
        print("Database restored successfully.")
    else:
        print("Database restore failed. The current data was not changed.")


@_admin_only
def run_data_management():
    options = [
        ("1", "u", "Export users (CSV)"),
        ("2", "b", "Export books (JSON)"),
        ("3", "i", "Import users (JSON or CSV)"),
        ("4", "m", "Import books (JSON or CSV)"),
        ("5", "k", "Create backup now"),
        ("6", "r", "Restore from backup"),
        ("0", "", "Back"),
    ]
    handlers = {"1": export_users_action, "2": export_books_action, "3": import_users_action,
                "4": import_books_action, "5": backup_now_action, "6": restore_action}
    run_menu("Main > Administrator > Data Management", options, handlers, help_func=show_help_overview)


# ---------------- Administrator main menu ----------------

def run_admin_menu():
    admin = auth_service.current_user
    if not auth_service.is_admin():
        print("Permission denied: administrator privileges are required.")
        return
    options = [
        ("1", "u", "User management"),
        ("2", "k", "Book management"),
        ("3", "c", "Circulation management"),
        ("4", "t", "System statistics"),
        ("5", "d", "Data import/export and backup"),
        ("6", "p", "Regular user functions"),
        ("0", "", "Logout and back to main menu"),
    ]
    handlers = {
        "1": run_user_management,
        "2": run_book_management,
        "3": run_circulation_management,
        "4": run_statistics,
        "5": run_data_management,
        "6": _admin_only(run_user_menu),
    }
    run_menu(f"Main > Administrator Menu ({admin['Name']})", options, handlers, help_func=show_help_overview)
