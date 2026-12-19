"""Administrator menus: user management, circulation, statistics and data tools."""

import os

from cli import help_text
from cli.book_menu import build_book_management_menu, print_loans, print_queue
from cli.console import (
    Menu,
    MenuItem,
    confirm,
    pause,
    print_error,
    print_info,
    print_result,
    print_section,
    print_table,
    print_title,
    prompt_validated,
)
from cli.forms import collect_user_details
from cli.user_menu import build_user_menu
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.borrow_service import borrow_service
from services.data_service import data_service
from services.statistics_service import statistics_service
from services.user_service import user_service
from utils.validators import validator


def _ensure_admin() -> bool:
    """Verify the current session belongs to an administrator before every admin operation."""
    if not auth_service.is_admin():
        print_error("Administrator privileges are required for this operation.")
        pause()
        return False
    return True


def _current_admin_id() -> str:
    return auth_service.current_user.student_id if auth_service.current_user else ""


# ---------- User management ----------

def list_users_flow() -> None:
    print_title("All Users")
    users = user_service.get_all_users()
    print_table(
        ["Student ID", "Name", "Role", "Contact", "Created"],
        [[u.student_id, u.name, u.role_label, u.tel or "-", u.create_time or "-"] for u in users],
    )
    pause()


def register_user_flow() -> None:
    print_title("Register a New User")
    details = collect_user_details()
    if details is None:
        print_info("Registration cancelled.")
        pause()
        return
    ok, message = user_service.register_user(
        details["student_id"], details["name"], details["password"], details["tel"]
    )
    print_result(ok, message)
    pause()


def update_user_flow() -> None:
    print_title("Update User Information")
    student_id = prompt_validated("Student ID", validator.validate_student_id)
    if student_id is None:
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_error("User not found.")
        pause()
        return
    print(f"Current: {user.name} | {user.role_label} | contact: {user.tel or '-'}")
    print_info("Press Enter to keep the current value.")
    name = prompt_validated("New name", validator.validate_name, optional=True)
    if name is None:
        return
    password = prompt_validated(
        "New password (visible; Enter to keep)", validator.validate_password, optional=True
    )
    if password is None:
        return
    tel = prompt_validated("New contact", validator.validate_tel, optional=True)
    if tel is None:
        return
    ok, message = user_service.update_user(
        student_id,
        name=name or None,
        password=password or None,
        tel=tel or None,
    )
    print_result(ok, message)
    pause()


def delete_user_flow() -> None:
    print_title("Delete a User")
    student_id = prompt_validated("Student ID to delete", validator.validate_student_id)
    if student_id is None:
        return
    if student_id == _current_admin_id():
        print_error("You cannot delete the account you are logged in with.")
        pause()
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_error("User not found.")
        pause()
        return
    if not confirm(f"Delete user '{user.name}' ({student_id}) and their records? This cannot be undone."):
        print_info("Deletion cancelled.")
        pause()
        return
    ok, message = user_service.delete_user(student_id)
    print_result(ok, message)
    pause()


def change_permission_flow() -> None:
    print_title("Modify User Permissions")
    student_id = prompt_validated("Student ID", validator.validate_student_id)
    if student_id is None:
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_error("User not found.")
        pause()
        return
    print(f"Current role of {user.name} ({student_id}): {user.role_label}")
    role = prompt_validated(
        "New role (1 = administrator, 0 = regular user)",
        lambda raw: (raw in ("0", "1"), "Role must be 0 (regular user) or 1 (administrator)."),
    )
    if role is None:
        return
    if student_id == _current_admin_id() and role == "0":
        print_error("You cannot remove your own administrator privileges.")
        pause()
        return
    if not confirm(f"Change role of {student_id} to {'administrator' if role == '1' else 'regular user'}?"):
        print_info("Change cancelled.")
        pause()
        return
    ok, message = user_service.set_user_role(student_id, role == "1")
    print_result(ok, message)
    pause()


def run_user_management():
    if not _ensure_admin():
        return None
    items = [
        MenuItem("List all users", list_users_flow, "l"),
        MenuItem("Register a new user", register_user_flow, "r"),
        MenuItem("Update user information", update_user_flow, "e"),
        MenuItem("Delete a user", delete_user_flow, "d"),
        MenuItem("Modify user permissions", change_permission_flow, "p"),
    ]
    return Menu(
        "User Management", items, help_func=help_text.show_help_menu, back_label="Back to administrator menu"
    ).run()


# ---------- Book management ----------

def run_book_management():
    if not _ensure_admin():
        return None
    return build_book_management_menu().run()


# ---------- Circulation management ----------

def view_all_loans_flow() -> None:
    print_title("All Active Loans")
    print_loans(borrow_service.get_all_active_loans(), show_student=True)
    pause()


def admin_borrow_flow() -> None:
    print_title("Borrow a Book for a User")
    student_id = prompt_validated("Borrower's student ID", validator.validate_student_id)
    if student_id is None:
        return
    book_id = prompt_validated("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.borrow_book(student_id, book_id)
    print_result(ok, message)
    pause()


def admin_return_flow() -> None:
    print_title("Return a Book for a User")
    student_id = prompt_validated("Borrower's student ID", validator.validate_student_id)
    if student_id is None:
        return
    book_id = prompt_validated("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.return_book(student_id, book_id)
    print_result(ok, message)
    pause()


def view_queue_flow() -> None:
    print_title("Reservation Queue")
    book_id = prompt_validated("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    print_queue(borrow_service.get_book_queue(book_id))
    pause()


def run_circulation_management():
    if not _ensure_admin():
        return None
    items = [
        MenuItem("View all active loans", view_all_loans_flow, "v"),
        MenuItem("Borrow a book for a user", admin_borrow_flow, "b"),
        MenuItem("Return a book for a user", admin_return_flow, "n"),
        MenuItem("View a book's reservation queue", view_queue_flow, "q"),
    ]
    return Menu(
        "Circulation Management", items, help_func=help_text.show_help_menu, back_label="Back to administrator menu"
    ).run()


# ---------- Statistics ----------

def overview_flow() -> None:
    print_title("System Overview")
    overview = statistics_service.get_overview()
    print(f"Total books          : {overview['total_books']}")
    print(f"Total copies         : {overview['total_copies']}")
    print(f"Total users          : {overview['total_users']}")
    print(f"Current loans        : {overview['active_loans']}")
    print(f"Current reservations : {overview['active_reservations']}")
    pause()


def low_stock_flow() -> None:
    print_title("Books With Insufficient Stock")
    rows = statistics_service.get_low_stock_books()
    if not rows:
        print_info("All books have sufficient stock.")
    else:
        print_table(["Title", "Book ID", "Stock"], [[r["BookName"], r["BookId"], r["NumStorage"]] for r in rows])
    pause()


def frequency_flow() -> None:
    print_title("Circulation Frequency")
    rows = statistics_service.get_circulation_frequency()
    print_table(
        ["Rank", "Title", "Book ID", "Times borrowed"],
        [[index, r["BookName"], r["BookId"], r["times"]] for index, r in enumerate(rows, start=1)],
    )
    pause()


def charts_flow() -> None:
    print_title("Generate Statistical Charts")
    paths = statistics_service.generate_charts()
    if not paths:
        print_error("No charts were generated (no data, or matplotlib/file error). See logs for details.")
    else:
        for path in paths:
            print_result(True, f"Chart saved: {path}")
    pause()


def run_statistics():
    if not _ensure_admin():
        return None
    items = [
        MenuItem("System overview", overview_flow, "o"),
        MenuItem("Books with insufficient stock", low_stock_flow, "w"),
        MenuItem("Circulation frequency ranking", frequency_flow, "f"),
        MenuItem("Generate statistical charts (PNG)", charts_flow, "g"),
    ]
    return Menu(
        "System Statistics", items, help_func=help_text.show_help_menu, back_label="Back to administrator menu"
    ).run()


# ---------- Data management ----------

def export_users_flow() -> None:
    print_title("Export Users (CSV)")
    path = data_service.export_users_csv()
    if path:
        print_result(True, f"Users exported to {path}")
    else:
        print_error("Export failed. Check file permissions and the logs.")
    pause()


def export_books_flow() -> None:
    print_title("Export Books (JSON)")
    path = data_service.export_books_json()
    if path:
        print_result(True, f"Books exported to {path}")
    else:
        print_error("Export failed. Check file permissions and the logs.")
    pause()


def _import_flow(kind: str, importer) -> None:
    print_title(f"Import {kind} (JSON or CSV)")
    path = prompt_validated("Path to the data file", lambda raw: validator.validate_text(raw, "File path", 260))
    if path is None:
        return
    ok, summary = importer(path.strip('"'))
    print_result(ok, summary)
    pause()


def import_books_flow() -> None:
    _import_flow("books", data_service.import_books_from_file)


def import_users_flow() -> None:
    _import_flow("users", data_service.import_users_from_file)


def backup_flow() -> None:
    print_title("Back Up Database")
    path = backup_service.backup_database()
    if path:
        print_result(True, f"Backup created: {path}")
    else:
        print_error("Backup failed. See logs for details.")
    pause()


def restore_flow() -> None:
    print_title("Restore Database From Backup")
    backups = backup_service.list_backups()
    if not backups:
        print_info("No backup files found in the backup directory.")
        pause()
        return
    print_section("Available backups")
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {os.path.basename(path)}")
    choice = prompt_validated(
        "Backup number",
        lambda raw: (raw.isdigit() and 1 <= int(raw) <= len(backups), "Enter a valid backup number."),
    )
    if choice is None:
        return
    if not confirm("Restoring replaces the current database (a safety backup is taken first). Continue?"):
        print_info("Restore cancelled.")
        pause()
        return
    ok = backup_service.restore_database(backups[int(choice) - 1])
    if ok:
        print_result(True, "Database restored successfully.")
    else:
        print_error("Restore failed. See logs for details.")
    pause()


def run_data_management():
    if not _ensure_admin():
        return None
    items = [
        MenuItem("Export users to CSV", export_users_flow, "u"),
        MenuItem("Export books to JSON", export_books_flow, "j"),
        MenuItem("Import books (JSON/CSV)", import_books_flow, "i"),
        MenuItem("Import users (JSON/CSV)", import_users_flow, "m"),
        MenuItem("Back up database", backup_flow, "k"),
        MenuItem("Restore database from backup", restore_flow, "r"),
    ]
    return Menu(
        "Data Import/Export and Backup",
        items,
        help_func=help_text.show_help_menu,
        back_label="Back to administrator menu",
    ).run()


# ---------- Regular user functions and top-level admin menu ----------

def run_user_functions():
    if not _ensure_admin():
        return None
    return build_user_menu(back_label="Back to administrator menu").run()


def build_admin_menu() -> Menu:
    user = auth_service.current_user
    name = user.name if user else "Administrator"
    items = [
        MenuItem("User management", run_user_management, "u"),
        MenuItem("Book management", run_book_management, "g"),
        MenuItem("Circulation management", run_circulation_management, "c"),
        MenuItem("System statistics and charts", run_statistics, "y"),
        MenuItem("Data import/export and backup", run_data_management, "d"),
        MenuItem("Regular user functions", run_user_functions, "f"),
        MenuItem("Log out", lambda: "logout", "l"),
    ]
    return Menu(
        f"Administrator Menu - {name}",
        items,
        help_func=help_text.show_help_menu,
        back_label="Log out and return to main menu",
    )
