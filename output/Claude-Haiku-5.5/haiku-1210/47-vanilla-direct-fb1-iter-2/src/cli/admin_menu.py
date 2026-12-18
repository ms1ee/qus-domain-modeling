"""Administrator menus: users, books, circulation, statistics, data and logs."""
import os

from cli import user_menu
from cli.console import (
    ask_text, confirm, pause, print_banner, print_table, run_menu, show_result,
)
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.data_io_service import data_io_service
from services.query_service import query_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.validators import validator

ADMIN_HELP = """
Administrator help
------------------
User management  : list, view, add, update, change role and delete accounts.
Book management  : list, search, add (ID must be unique), update and delete books.
                   A book can only be deleted when it has no circulation records.
Circulation      : borrow/return on behalf of a user, list active and overdue loans.
Statistics       : totals, low-stock books (fewer than 3 copies), circulation
                   ranking, and PNG charts saved in data/charts.
Data & backup    : export/import users and books (JSON or CSV), create/restore backups.
Regular functions: the same functions available to regular users.
Shortcuts        : option number, 'h' for help, 'b' to go back.
"""

ADMIN_CONTEXT = "Administrator"


def require_admin() -> bool:
    if not auth_service.is_logged_in() or not auth_service.is_admin():
        show_result(False, "Permission denied: administrator privileges are required.")
        return False
    return True


def _cancelled(*values) -> bool:
    return any(value is None for value in values)


def _is_admin_session() -> bool:
    return auth_service.is_logged_in() and auth_service.is_admin()


# ---------------------------------------------------------------- user management

def list_users_action():
    if not require_admin():
        return
    users = user_service.get_all_users()
    for user in users:
        user["Role"] = "Administrator" if int(user.get("IsAdmin") or 0) == 1 else "Regular User"
    print_banner("All Users")
    print_table(users, [("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
                        ("tel", "Contact"), ("CreateTime", "Created")])
    pause()


def view_user_action():
    if not require_admin():
        return
    student_id = ask_text("Student ID", validator.validate_student_id)
    if student_id is None:
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        show_result(False, "User not found.")
        return
    role = "Administrator" if int(user.get("IsAdmin") or 0) == 1 else "Regular User"
    print(f"\nStudent ID : {user['StudentId']}\nName       : {user['Name']}\n"
          f"Role       : {role}\nContact    : {user.get('tel') or '-'}\n"
          f"Created    : {user.get('CreateTime')}\nUpdated    : {user.get('UpdateTime')}")
    pause()


def add_user_action():
    if not require_admin():
        return
    print_banner("Add User")
    student_id = ask_text("Student ID (letters/digits, max 20)", validator.validate_student_id)
    if _cancelled(student_id):
        return
    if user_service.get_user_by_id(student_id):
        show_result(False, "This student ID is already registered.")
        return
    name = ask_text("Name", validator.validate_name)
    password = ask_text("Password (6-32 characters)", validator.validate_password, secret=True)
    tel = ask_text("Contact (phone/email)", validator.validate_contact, optional=True)
    if _cancelled(name, password, tel):
        return
    ok, msg = user_service.register_user(student_id, name, password, tel or None)
    if ok and confirm("Grant administrator privileges to this user?"):
        granted, grant_msg = user_service.set_user_role(student_id, True)
        msg += " " + grant_msg
    show_result(ok, msg)


def update_user_action():
    if not require_admin():
        return
    student_id = ask_text("Student ID to update", validator.validate_student_id)
    if student_id is None:
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        show_result(False, "User not found.")
        return
    print(f"Current name: {user['Name']}  contact: {user.get('tel') or '-'}")
    print("Press Enter to keep a field unchanged.")
    name = ask_text("New name", validator.validate_name, optional=True)
    password = ask_text("New password", validator.validate_password, optional=True, secret=True)
    tel = ask_text("New contact", validator.validate_contact, optional=True)
    if _cancelled(name, password, tel):
        return
    ok, msg = user_service.update_user(
        student_id,
        name=name or None,
        password=password or None,
        tel=tel or None,
    )
    show_result(ok, msg)


def change_role_action():
    if not require_admin():
        return
    student_id = ask_text("Student ID", validator.validate_student_id)
    if student_id is None:
        return
    grant = confirm(f"Make user {student_id} an administrator? (answer 'n' to revoke administrator rights)")
    ok, msg = user_service.set_user_role(student_id, grant)
    show_result(ok, msg)


def delete_user_action():
    if not require_admin():
        return
    student_id = ask_text("Student ID to delete", validator.validate_student_id)
    if student_id is None:
        return
    if student_id == auth_service.current_user["StudentId"]:
        show_result(False, "You cannot delete the account you are currently using.")
        return
    if user_service.get_user_by_id(student_id) is None:
        show_result(False, "User not found.")
        return
    if not confirm(f"Permanently delete user {student_id} and their circulation history?"):
        show_result(False, "Deletion cancelled.")
        return
    ok, msg = user_service.delete_user(student_id)
    show_result(ok, msg)


def user_management_menu():
    if not require_admin():
        return
    run_menu("User Management", [
        ("1", "List all users", list_users_action),
        ("2", "View user details", view_user_action),
        ("3", "Add user", add_user_action),
        ("4", "Update user", update_user_action),
        ("5", "Change user role", change_role_action),
        ("6", "Delete user", delete_user_action),
    ], help_text=ADMIN_HELP, is_active=_is_admin_session, back_label="Back")


# ---------------------------------------------------------------- book management

def add_book_action():
    if not require_admin():
        return
    print_banner("Add Book")
    book_id = ask_text("Book ID (letters/digits/hyphens, max 30)", validator.validate_book_id)
    if book_id is None:
        return
    if book_service.get_book_by_id(book_id):
        show_result(False, f"Book ID '{book_id}' already exists.")
        return
    title = ask_text("Title", validator.validate_book_name)
    author = ask_text("Author", validator.validate_author)
    category = ask_text("Category", validator.validate_category, optional=True)
    publisher = ask_text("Publisher", validator.validate_publisher, optional=True)
    publish_time = ask_text("Publication date (YYYY-MM-DD)", validator.validate_date, optional=True)
    stock = ask_text("Stock quantity (non-negative integer)", validator.validate_stock_quantity)
    if _cancelled(title, author, category, publisher, publish_time, stock):
        return
    ok, msg = book_service.add_book(
        title, book_id, author, category or None, publisher or None,
        publish_time or None, int(stock))
    show_result(ok, msg)


def update_book_action():
    if not require_admin():
        return
    book_id = ask_text("Book ID to update", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        show_result(False, "Book not found.")
        return
    print(f"Current: '{book['BookName']}' by {book['Auth']}, stock {book['NumStorage']}, "
          f"available {book['NumCanBorrow']}")
    print("Press Enter to keep a field unchanged.")
    title = ask_text("New title", validator.validate_book_name, optional=True)
    author = ask_text("New author", validator.validate_author, optional=True)
    category = ask_text("New category", validator.validate_category, optional=True)
    publisher = ask_text("New publisher", validator.validate_publisher, optional=True)
    publish_time = ask_text("New publication date", validator.validate_date, optional=True)
    stock = ask_text("New stock quantity", validator.validate_stock_quantity, optional=True)
    if _cancelled(title, author, category, publisher, publish_time, stock):
        return
    ok, msg = book_service.update_book(
        book_id,
        book_name=title or None,
        auth=author or None,
        category=category or None,
        publisher=publisher or None,
        publish_time=publish_time or None,
        num_storage=int(stock) if stock else None,
    )
    show_result(ok, msg)


def delete_book_action():
    if not require_admin():
        return
    book_id = ask_text("Book ID to delete", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        show_result(False, "Book not found.")
        return
    print(f"Book: '{book['BookName']}' by {book['Auth']} (ID {book_id})")
    if not confirm("Permanently delete this book? This cannot be undone"):
        show_result(False, "Deletion cancelled.")
        return
    ok, msg = book_service.delete_book(book_id)
    show_result(ok, msg)


def list_books_action():
    if not require_admin():
        return
    print_banner("All Books")
    print_table(book_service.get_all_books(), user_menu.BOOK_COLUMNS)
    pause()


def book_management_menu():
    if not require_admin():
        return
    run_menu("Book Management", [
        ("1", "List all books", list_books_action),
        ("2", "Search books", user_menu.search_action),
        ("3", "Add book", add_book_action),
        ("4", "Update book", update_book_action),
        ("5", "Delete book", delete_book_action),
    ], help_text=ADMIN_HELP, is_active=_is_admin_session, back_label="Back")


# ---------------------------------------------------------------- circulation

def borrow_for_user_action():
    if not require_admin():
        return
    student_id = ask_text("Student ID of the borrower", validator.validate_student_id)
    if student_id is None:
        return
    user_menu.borrow_action(student_id)


def return_for_user_action():
    if not require_admin():
        return
    student_id = ask_text("Student ID of the borrower", validator.validate_student_id)
    if student_id is None:
        return
    user_menu.return_action(student_id)


def active_loans_action():
    if not require_admin():
        return
    print_banner("Active Loans")
    print_table(query_service.all_active_loans(), [
        ("StudentId", "Student ID"), ("Name", "Name"), ("BookId", "Book ID"),
        ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("DueDate", "Due"),
    ])
    pause()


def overdue_loans_action():
    if not require_admin():
        return
    print_banner("Overdue Loans")
    print_table(query_service.overdue_loans(), [
        ("StudentId", "Student ID"), ("Name", "Name"), ("BookId", "Book ID"),
        ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("DueDate", "Due"),
    ])
    pause()


def circulation_management_menu():
    if not require_admin():
        return
    run_menu("Circulation Management", [
        ("1", "Borrow a book for a user", borrow_for_user_action),
        ("2", "Return a book for a user", return_for_user_action),
        ("3", "List active loans", active_loans_action),
        ("4", "List overdue loans", overdue_loans_action),
    ], help_text=ADMIN_HELP, is_active=_is_admin_session, back_label="Back")


# ---------------------------------------------------------------- statistics

def stats_overview_action():
    if not require_admin():
        return
    stats = query_service.system_stats()
    print_banner("System Statistics")
    print(f"Total books          : {stats['total_books']}")
    print(f"Total users          : {stats['total_users']}")
    print(f"Total copies         : {stats['total_copies']}")
    print(f"Available copies     : {stats['available_copies']}")
    print(f"Current loans        : {stats['active_loans']}")
    print(f"Current reservations : {stats['active_reservations']}")
    print(f"Overdue loans        : {stats['overdue_count']}")
    print(f"\nBooks with insufficient stock (fewer than 3 copies):")
    print_table(stats["low_stock"], [("BookId", "Book ID"), ("BookName", "Title"),
                                     ("NumStorage", "Current stock")])
    print("\nCirculation frequency (most circulated first):")
    print_table(stats["circulation_frequency"], [("BookId", "Book ID"), ("BookName", "Title"),
                                                 ("times", "Times circulated")])
    pause()


def stats_charts_action():
    if not require_admin():
        return
    stats = query_service.system_stats()
    paths = chart_generator.generate_statistics_charts(stats)
    if not paths:
        show_result(False, "No chart data is available yet.")
        return
    print("\nCharts saved:")
    for path in paths:
        print(f"  {path}")
    show_result(True, f"{len(paths)} chart(s) generated.")


def statistics_menu():
    if not require_admin():
        return
    run_menu("System Statistics", [
        ("1", "Statistics overview", stats_overview_action),
        ("2", "Generate PNG charts", stats_charts_action),
    ], help_text=ADMIN_HELP, is_active=_is_admin_session, back_label="Back")


# ---------------------------------------------------------------- data and backup

def _ask_path(label, default):
    raw = ask_text(f"{label} (Enter for {default})", optional=True)
    if raw is None:
        return None
    return raw or default


def export_users_action():
    if not require_admin():
        return
    path = _ask_path("Output file (.csv or .json)", os.path.join(FILE_PATHS["export_dir"], "users.csv"))
    if path is None:
        return
    ok, msg = data_io_service.export_users(path)
    show_result(ok, msg)


def export_books_action():
    if not require_admin():
        return
    path = _ask_path("Output file (.json or .csv)", os.path.join(FILE_PATHS["export_dir"], "books.json"))
    if path is None:
        return
    ok, msg = data_io_service.export_books(path)
    show_result(ok, msg)


def import_users_action():
    if not require_admin():
        return
    path = ask_text("Input file path (.json or .csv)")
    if path is None:
        return
    if not confirm("Import these users? Existing student IDs will be skipped"):
        show_result(False, "Import cancelled.")
        return
    ok, msg = data_io_service.import_users(path)
    show_result(ok, msg)


def import_books_action():
    if not require_admin():
        return
    path = ask_text("Input file path (.json or .csv)")
    if path is None:
        return
    if not confirm("Import these books? Existing book IDs will be skipped"):
        show_result(False, "Import cancelled.")
        return
    ok, msg = data_io_service.import_books(path)
    show_result(ok, msg)


def backup_action():
    if not require_admin():
        return
    path = backup_service.backup_database()
    if path:
        show_result(True, f"Backup saved to {path}")
    else:
        show_result(False, "Backup failed. See the system log for details.")


def list_backups_action():
    if not require_admin():
        return
    backups = backup_service.list_backups()
    print_banner("Available Backups")
    if not backups:
        print("No backup files found in data/backup.")
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {path}")
    pause()


def restore_action():
    if not require_admin():
        return
    backups = backup_service.list_backups()
    if backups:
        print("Available backups:")
        for path in backups:
            print(f"  {path}")
    path = ask_text("Full path of the backup file to restore")
    if path is None:
        return
    if not confirm("Restoring replaces the current database (a safety backup is made first). Continue"):
        show_result(False, "Restore cancelled.")
        return
    ok = backup_service.restore_database(path)
    show_result(ok, "Database restored from backup." if ok else
                "Restore failed. The file may be missing, invalid or unreadable.")


def data_menu():
    if not require_admin():
        return
    run_menu("Data Import/Export & Backup", [
        ("1", "Export users (CSV/JSON)", export_users_action),
        ("2", "Export books (JSON/CSV)", export_books_action),
        ("3", "Import users (JSON/CSV)", import_users_action),
        ("4", "Import books (JSON/CSV)", import_books_action),
        ("5", "Create backup now", backup_action),
        ("6", "Restore from backup", restore_action),
        ("7", "List backups", list_backups_action),
    ], help_text=ADMIN_HELP, is_active=_is_admin_session, back_label="Back")


# ---------------------------------------------------------------- logs

def view_log_action():
    if not require_admin():
        return
    path = FILE_PATHS["log_file"]
    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()[-30:]
    except FileNotFoundError:
        show_result(False, "No log file exists yet.")
        return
    except PermissionError:
        show_result(False, "Permission denied while reading the log file.")
        return
    except OSError:
        show_result(False, "The log file could not be read.")
        return
    print_banner("Last 30 log entries")
    print("".join(lines) if lines else "The log is empty.")
    pause()


# ---------------------------------------------------------------- top level

def run_admin_menu():
    """Show the administrator main menu."""
    if not require_admin():
        return
    run_menu(
        "Administrator Menu",
        [
            ("1", "User management", user_management_menu),
            ("2", "Book management", book_management_menu),
            ("3", "Circulation management", circulation_management_menu),
            ("4", "System statistics & charts", statistics_menu),
            ("5", "Data import/export & backup", data_menu),
            ("6", "Regular user functions", lambda: user_menu.run_user_menu(as_admin=True)),
            ("7", "View system log", view_log_action),
        ],
        help_text=ADMIN_HELP,
        is_active=_is_admin_session,
        back_label="Logout",
    )
