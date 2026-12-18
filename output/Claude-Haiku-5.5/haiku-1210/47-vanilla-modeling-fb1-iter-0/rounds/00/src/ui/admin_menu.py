"""Administrator menus: user, book, circulation, statistics and data management."""
import os
from functools import wraps

from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_service import data_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui.console import (
    ask,
    ask_validated,
    confirm,
    optional,
    print_header,
    print_table,
    run_menu,
    show_result,
)
from ui.help_text import show_help
from ui.user_menu import BOOK_COLUMNS, ask_book_id, run_user_menu, search_books_prompt, show_book_status
from utils.logger import read_recent_logs
from utils.validators import validator

USER_COLUMNS = [
    ("StudentId", "Student ID"), ("Name", "Name"), ("IsAdmin", "Admin"),
    ("tel", "Contact"), ("CreateTime", "Created"),
]


def admin_only(func):
    """Verify administrator permission before running a menu action."""
    @wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_admin():
            print("  [ERROR] Access denied: administrator privileges required.")
            return None
        return func(*args, **kwargs)
    return wrapper


def _optional_path(prompt):
    return ask(prompt).strip() or None


# ---------------- User management ----------------
@admin_only
def _add_user():
    sid = ask_validated("Student ID", validator.validate_student_id)
    if sid is None:
        return
    name = ask_validated("Name", validator.validate_name)
    if name is None:
        return
    password = ask_validated("Password (6-32 characters)", validator.validate_password)
    if password is None:
        return
    tel = ask_validated("Contact (optional)", validator.validate_tel, required=False)
    if tel is None:
        return
    ok, msg = user_service.register_user(sid, name, password, tel or None)
    show_result(ok, msg)
    if ok and confirm("Grant administrator privileges to this user?"):
        show_result(*user_service.set_admin_flag(sid, True))


@admin_only
def _list_users():
    users = user_service.get_all_users()
    print(f"  Total users: {len(users)}")
    print_table([u.to_row() for u in users], USER_COLUMNS)


@admin_only
def _view_user():
    sid = ask_validated("Student ID", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  [ERROR] User not found.")
        return
    print_table([user.to_row()], USER_COLUMNS)


@admin_only
def _update_user():
    sid = ask_validated("Student ID of user to update", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  [ERROR] User not found.")
        return
    print(f"  Current name: {user.name}, contact: {user.tel or '-'}. Leave a field blank to keep it.")
    name = ask("New name: ")
    tel = ask("New contact (type 'none' to clear): ")
    password = ask("New password (6-32 characters): ")
    kwargs = {}
    if name:
        kwargs["name"] = name
    if tel:
        kwargs["tel"] = "" if tel.lower() == "none" else tel
    if password:
        kwargs["password"] = password
    if not kwargs:
        print("  No changes were entered.")
        return
    show_result(*user_service.update_user(sid, **kwargs))


@admin_only
def _delete_user():
    sid = ask_validated("Student ID of user to delete", validator.validate_student_id)
    if sid is None:
        return
    if sid == auth_service.current_user.student_id:
        print("  [ERROR] You cannot delete your own account.")
        return
    if not confirm(f"Delete user '{sid}'? This cannot be undone."):
        print("  Deletion cancelled.")
        return
    show_result(*user_service.delete_user(sid))


@admin_only
def _set_permission():
    sid = ask_validated("Student ID", validator.validate_student_id)
    if sid is None:
        return
    if sid == auth_service.current_user.student_id:
        print("  [ERROR] You cannot change your own permission level.")
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  [ERROR] User not found.")
        return
    print(f"  Current role: {'administrator' if user.admin else 'regular user'}")
    grant = confirm("Grant administrator privileges? (No = regular user)")
    show_result(*user_service.set_admin_flag(sid, grant))


@admin_only
def _user_menu():
    run_menu("User Management", [
        ("1", "a", "Add user", _add_user),
        ("2", "l", "List all users", _list_users),
        ("3", "v", "View user details", _view_user),
        ("4", "e", "Update user information", _update_user),
        ("5", "d", "Delete user", _delete_user),
        ("6", "p", "Set user permission level", _set_permission),
    ])


# ---------------- Book management ----------------
@admin_only
def _add_book():
    def unique_book_id(value):
        ok, err = validator.validate_book_id(value)
        if not ok:
            return ok, err
        if book_service.get_book_by_id(value) is not None:
            return False, "This book ID already exists."
        return True, ""

    title = ask_validated("Book title", validator.validate_book_name)
    if title is None:
        return
    book_id = ask_validated("Book ID (unique)", unique_book_id)
    if book_id is None:
        return
    author = ask_validated("Author", validator.validate_author)
    if author is None:
        return
    category = ask_validated("Category (optional)", validator.validate_category, required=False)
    if category is None:
        return
    publisher = ask_validated("Publisher (optional)", validator.validate_publisher, required=False)
    if publisher is None:
        return
    publish_date = ask_validated("Publication date YYYY-MM-DD (optional)", optional(validator.validate_date), required=False)
    if publish_date is None:
        return
    stock = ask_validated("Stock quantity (default 0)", optional(validator.validate_stock), required=False)
    if stock is None:
        return
    show_result(*book_service.add_book(title, book_id, author, category or None,
                                       publisher or None, publish_date or None, stock or 0))


@admin_only
def _list_books():
    books = book_service.get_all_books()
    print(f"  Total books: {len(books)}")
    print_table([b.to_row() for b in books], BOOK_COLUMNS)


@admin_only
def _update_book():
    book_id = ask_book_id()
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  [ERROR] Book not found.")
        return
    print(f"  Editing '{book.book_name}'. Leave a field blank to keep its current value.")
    fields = {
        "book_name": ask("New title: "),
        "auth": ask("New author: "),
        "category": ask("New category: "),
        "publisher": ask("New publisher: "),
        "publish_time": ask("New publication date (YYYY-MM-DD): "),
        "num_storage": ask("New stock quantity: "),
    }
    changes = {k: v for k, v in fields.items() if v}
    if not changes:
        print("  No changes were entered.")
        return
    show_result(*book_service.update_book(book_id, **changes))


@admin_only
def _delete_book():
    book_id = ask_book_id()
    if book_id is None:
        return
    if not confirm(f"Delete book '{book_id}'? Only books without circulation records can be deleted."):
        print("  Deletion cancelled.")
        return
    show_result(*book_service.delete_book(book_id))


@admin_only
def _import_books():
    path = ask("Path to JSON or CSV file: ")
    if not path:
        print("  [ERROR] A file path is required.")
        return
    ok, msg = data_service.import_books(path)
    show_result(ok, msg)


@admin_only
def _export_books():
    path = _optional_path("Output file path (blank = data/export/books_export.json): ")
    show_result(*data_service.export_books(path))


@admin_only
def _book_menu():
    run_menu("Book Management", [
        ("1", "a", "Add book", _add_book),
        ("2", "l", "List all books", _list_books),
        ("3", "s", "Search books", search_books_prompt),
        ("4", "u", "Update book information", _update_book),
        ("5", "d", "Delete book", _delete_book),
        ("6", "g", "Book status and circulation", show_book_status),
        ("7", "i", "Import books (JSON/CSV)", _import_books),
        ("8", "x", "Export books (JSON/CSV)", _export_books),
    ])


# ---------------- Circulation management ----------------
@admin_only
def _active_loans():
    loans = borrow_service.get_active_loans()
    print(f"  Active loans: {len(loans)}")
    print_table([l.to_row() for l in loans],
                [("StudentId", "Student ID"), ("StudentName", "Name"), ("BookId", "Book ID"),
                 ("BookName", "Title"), ("BorrowTime", "Borrowed on"), ("DueDate", "Due date"), ("Status", "Status")])


@admin_only
def _overdue_loans():
    loans = borrow_service.get_overdue_loans()
    print(f"  Overdue loans: {len(loans)}")
    print_table([l.to_row() for l in loans],
                [("StudentId", "Student ID"), ("StudentName", "Name"), ("BookId", "Book ID"),
                 ("BookName", "Title"), ("DueDate", "Due date")])


@admin_only
def _reservation_queue():
    book_id = ask_book_id()
    if book_id is None:
        return
    queue = borrow_service.get_reservation_queue(book_id)
    print_table([q.to_row() for q in queue],
                [("QueueNo", "Queue no."), ("StudentId", "Student ID"), ("StudentName", "Name"),
                 ("BorrowTime", "Requested on")])


@admin_only
def _process_return():
    sid = ask_validated("Student ID of borrower", validator.validate_student_id)
    if sid is None:
        return
    book_id = ask_book_id()
    if book_id is None:
        return
    show_result(*borrow_service.return_book(sid, book_id))


@admin_only
def _circulation_menu():
    run_menu("Circulation Management", [
        ("1", "a", "Active loans", _active_loans),
        ("2", "o", "Overdue loans", _overdue_loans),
        ("3", "r", "Reservation queue for a book", _reservation_queue),
        ("4", "t", "Process return on behalf of a user", _process_return),
    ])


# ---------------- Statistics ----------------
@admin_only
def _overview():
    data = stats_service.get_overview()
    print(f"  Total books           : {data['total_books']}")
    print(f"  Total users           : {data['total_users']}")
    print(f"  Current loans         : {data['active_loans']}")
    print(f"  Current reservations  : {data['active_reservations']}")


@admin_only
def _low_stock():
    rows = stats_service.get_low_stock_books()
    print(f"  Books with stock below 3: {len(rows)}")
    print_table(rows, [("BookName", "Title"), ("BookId", "Book ID"), ("NumStorage", "Current stock")])


@admin_only
def _frequency():
    rows = stats_service.get_circulation_frequency()
    print_table(rows, [("BookName", "Title"), ("BookId", "Book ID"), ("Times", "Circulations")])


@admin_only
def _charts():
    from utils.chart_generator import chart_generator
    paths = chart_generator.generate_all_charts()
    if not paths:
        print("  [ERROR] No charts were generated (no data or the chart folder is not writable).")
        return
    for path in paths:
        print(f"  Chart saved: {path}")


@admin_only
def _statistics_menu():
    run_menu("System Statistics", [
        ("1", "o", "Overview", _overview),
        ("2", "l", "Low-stock books", _low_stock),
        ("3", "f", "Circulation frequency", _frequency),
        ("4", "c", "Generate charts (PNG)", _charts),
    ])


# ---------------- Data management ----------------
@admin_only
def _export_users():
    path = _optional_path("Output file path (blank = data/export/users_export.csv): ")
    show_result(*data_service.export_users(path))


@admin_only
def _import_users():
    path = ask("Path to JSON or CSV file: ")
    if not path:
        print("  [ERROR] A file path is required.")
        return
    show_result(*data_service.import_users(path))


@admin_only
def _backup():
    show_result(*data_service.backup_database())


@admin_only
def _restore():
    backups = data_service.list_backups()
    if not backups:
        print("  No backup files found in data/backup.")
        return
    for index, path in enumerate(backups[:10], start=1):
        print(f"  {index}. {os.path.basename(path)}")
    choice = ask("Enter backup number to restore (b to cancel): ")
    if choice.lower() == "b":
        return
    if not choice.isdigit() or not 1 <= int(choice) <= min(10, len(backups)):
        print("  [ERROR] Invalid backup number.")
        return
    if not confirm("Restoring overwrites the current database. Continue?"):
        print("  Restore cancelled.")
        return
    show_result(*data_service.restore_database(backups[int(choice) - 1]))


@admin_only
def _list_backups():
    backups = data_service.list_backups()
    if not backups:
        print("  No backup files found in data/backup.")
    for path in backups:
        print(f"  {os.path.basename(path)}")


@admin_only
def _data_menu():
    run_menu("Data Management", [
        ("1", "e", "Export user data (CSV/JSON)", _export_users),
        ("2", "i", "Import users (JSON/CSV)", _import_users),
        ("3", "b", "Back up database now", _backup),
        ("4", "r", "Restore database from backup", _restore),
        ("5", "v", "List backups", _list_backups),
    ])


@admin_only
def _view_logs():
    lines = read_recent_logs(30)
    if lines is None:
        print("  [ERROR] The log file could not be read.")
        return
    if not lines:
        print("  The log file is empty or does not exist yet.")
        return
    print_header("Recent system log entries")
    for line in lines:
        print(f"  {line}")


@admin_only
def run_admin_menu() -> None:
    if not auth_service.is_admin():
        print("  [ERROR] Access denied: administrator privileges required.")
        return
    options = [
        ("1", "u", "User management", _user_menu),
        ("2", "k", "Book management", _book_menu),
        ("3", "c", "Circulation management", _circulation_menu),
        ("4", "i", "System statistics and charts", _statistics_menu),
        ("5", "f", "Regular user functions", lambda: run_user_menu(as_admin_context=True)),
        ("6", "x", "Data import/export, backup and recovery", _data_menu),
        ("7", "l", "View system logs", _view_logs),
        ("8", "h", "Help", show_help),
    ]
    run_menu(f"Administrator Menu - {auth_service.current_user.name}", options, exit_label="Logout")
    auth_service.logout()
