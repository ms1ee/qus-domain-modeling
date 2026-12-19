"""Administrator menus: user management, book management, circulation, statistics and data tools."""
import os

from config.settings import FILE_PATHS, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui.book_menu import run_book_menu
from ui.console import (
    ask_field, ask_secret, confirm, print_error, print_header, print_info, print_success, show_result,
)
from ui.display import print_loans, print_reservations, print_user_details, print_user_table
from ui.menu import Menu
from ui.user_menu import register_user_flow, run_user_menu
from utils.logger import read_recent_logs
from utils.validators import validator


def _require_admin():
    if not auth_service.has_permission("user_management"):
        print_error("Administrator privileges are required for this function.")
        return False
    return True


def _optional_path(label):
    return ask_field(label, optional=True).strip().strip('"')


# ---------- User management ----------

def list_users_flow():
    print_header("All Users")
    print_user_table(user_service.get_all_users())


def view_user_flow():
    sid = ask_field("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
        return
    print_user_details(user)
    history = None
    from services.borrow_service import borrow_service as bs
    history = bs.get_user_history(user.student_id)
    if history:
        print_info(f"Currently borrowed: {len(history['current'])}, reservations: {len(history['reservations'])}, "
                   f"returned records: {len(history['returned'])}")


def update_user_flow():
    sid = ask_field("Student ID to update", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
        return
    print_user_details(user)
    print_info("Leave a field blank to keep its current value.")
    name = ask_field("New name", validator.validate_name, optional=True)
    tel = ask_field("New contact", validator.validate_tel, optional=True)
    password = ask_secret("New password (blank to keep)")
    ok, message = user_service.update_user(sid, name=name or None, password=password or None, tel=tel or None)
    show_result(ok, message)


def change_permission_flow():
    sid = ask_field("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
        return
    print_info(f"Current role: {user.role_name}")
    role = ask_field("New role (1 = Administrator, 0 = Regular User)",
                     lambda v: (v in ("0", "1"), "Enter 0 or 1."))
    if not confirm(f"Change role of '{sid}' to {'Administrator' if role == '1' else 'Regular User'}?"):
        print_info("Change cancelled.")
        return
    ok, message = user_service.set_admin_permission(sid, role == "1", actor_id=auth_service.current_user.student_id)
    show_result(ok, message)
    if ok and sid == auth_service.current_user.student_id:
        auth_service.refresh_current_user()


def delete_user_flow():
    sid = ask_field("Student ID to delete", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
        return
    print_user_details(user)
    if not confirm(f"Permanently delete user '{sid}' and their circulation records?"):
        print_info("Deletion cancelled.")
        return
    ok, message = user_service.delete_user(sid, actor_id=auth_service.current_user.student_id)
    show_result(ok, message)


def create_admin_user_flow():
    print_header("Create User Account")
    sid = ask_field("Student ID", validator.validate_student_id)
    name = ask_field("Name", validator.validate_name)
    password = ask_secret("Initial password")
    role = ask_field("Role (1 = Administrator, 0 = Regular User)", lambda v: (v in ("0", "1"), "Enter 0 or 1."))
    tel = ask_field("Contact", validator.validate_tel, optional=True)
    ok, message = user_service.add_user(sid, name, password, is_admin=int(role), tel=tel or None)
    show_result(ok, message)


def run_user_management():
    if not _require_admin():
        return None
    menu = Menu("User Management", back_label="Back to administrator menu")
    menu.add_item("List all users", list_users_flow, "l")
    menu.add_item("View user details", view_user_flow, "v")
    menu.add_item("Create user account", create_admin_user_flow, "c")
    menu.add_item("Update user information", update_user_flow, "u")
    menu.add_item("Change user role (permission)", change_permission_flow, "p")
    menu.add_item("Delete user", delete_user_flow, "x")
    return menu.run()


# ---------- Circulation management ----------

def active_loans_flow():
    print_header("Active Loans")
    print_loans(borrow_service.get_active_loans())


def reservation_queue_flow():
    print_header("Reservation Queue")
    print_reservations(borrow_service.get_reservation_queue())


def borrow_for_user_flow():
    sid = ask_field("Student ID", validator.validate_student_id)
    book_id = ask_field("Book ID", validator.validate_book_id)
    ok, message = borrow_service.borrow_book(sid, book_id)
    show_result(ok, message)


def return_for_user_flow():
    sid = ask_field("Student ID", validator.validate_student_id)
    book_id = ask_field("Book ID", validator.validate_book_id)
    ok, message = borrow_service.return_book(sid, book_id)
    show_result(ok, message)


def run_circulation_menu():
    if not _require_admin():
        return None
    menu = Menu("Circulation Management", back_label="Back to administrator menu")
    menu.add_item("View active loans (overdue flagged)", active_loans_flow, "l")
    menu.add_item("View reservation queue", reservation_queue_flow, "q")
    menu.add_item("Borrow a book for a user", borrow_for_user_flow, "b2")
    menu.add_item("Return a book for a user", return_for_user_flow, "r")
    return menu.run()


# ---------- Statistics ----------

def summary_flow():
    summary = stats_service.get_summary()
    if summary is None:
        print_error("Statistics are unavailable right now.")
        return
    print_header("System Summary")
    print(f"  Total book titles      : {summary['total_books']}")
    print(f"  Total copies in stock  : {summary['total_copies']}")
    print(f"  Available copies       : {summary['available_copies']}")
    print(f"  Total users            : {summary['total_users']}")
    print(f"  Current loans          : {summary['active_loans']}")
    print(f"  Current reservations   : {summary['active_reservations']}")


def low_stock_flow():
    rows = stats_service.low_stock_books(LOW_STOCK_THRESHOLD)
    print_header(f"Books with stock below {LOW_STOCK_THRESHOLD}")
    if not rows:
        print_info("No books are low on stock.")
        return
    print(f"  {'Title':<40}{'Stock':>8}")
    for row in rows:
        print(f"  {str(row['title'])[:38]:<40}{row['stock']:>8}")


def frequency_flow():
    rows = stats_service.circulation_frequency()
    print_header("Circulation Frequency (highest first)")
    if not rows:
        print_info("No books in the catalogue.")
        return
    print(f"  {'Book ID':<16}{'Title':<40}{'Times':>8}")
    for row in rows:
        print(f"  {str(row['book_id'])[:14]:<16}{str(row['title'])[:38]:<40}{row['times']:>8}")


def charts_flow():
    paths = stats_service.generate_charts()
    if not paths:
        print_error("No charts were generated (no data, or matplotlib is unavailable).")
        return
    for path in paths:
        print_success(f"Chart saved: {path}")


def run_statistics_menu():
    if not _require_admin():
        return None
    menu = Menu("System Statistics", back_label="Back to administrator menu")
    menu.add_item("Summary totals", summary_flow, "t")
    menu.add_item("Low stock books", low_stock_flow, "o")
    menu.add_item("Circulation frequency ranking", frequency_flow, "f")
    menu.add_item("Generate statistical charts (PNG)", charts_flow, "c")
    return menu.run()


# ---------- Data management ----------

def export_users_flow():
    path = _optional_path("Output CSV path (Enter for default)")
    result = data_io_service.export_users_csv(path or None)
    if result:
        print_success(f"Users exported to {result}")
    else:
        print_error("Export failed. Check the path and permissions.")


def export_books_flow():
    path = _optional_path("Output JSON path (Enter for default)")
    result = data_io_service.export_books_json(path or None)
    if result:
        print_success(f"Books exported to {result}")
    else:
        print_error("Export failed. Check the path and permissions.")


def import_users_flow():
    path = ask_field("Path to user file (.json or .csv)")
    ok, message = data_io_service.import_users(path)
    show_result(ok, message)


def import_books_flow():
    path = ask_field("Path to book file (.json or .csv)")
    ok, message = data_io_service.import_books(path)
    show_result(ok, message)


def backup_now_flow():
    path = backup_service.backup_database()
    if path:
        print_success(f"Backup created: {path}")
    else:
        print_error("Backup failed. See the system log for details.")


def list_backups_flow():
    backups = backup_service.list_backups()
    print_header(f"Backups in {FILE_PATHS['backup_dir']}")
    if not backups:
        print_info("No backup files found.")
    for path in backups:
        print(f"  {os.path.basename(path)}")


def restore_backup_flow():
    path = ask_field("Path to backup file (.db)")
    if not confirm("Restoring replaces the current database. Continue?"):
        print_info("Restore cancelled.")
        return
    ok, message = backup_service.restore_database(path)
    show_result(ok, message)


def view_logs_flow():
    lines = read_recent_logs(20)
    print_header("Recent System Log")
    if lines is None:
        print_error("Log file not found or cannot be read.")
        return
    for line in lines:
        print(f"  {line}")


def run_data_menu():
    if not _require_admin():
        return None
    menu = Menu("Data Import/Export, Backup and Logs", back_label="Back to administrator menu")
    menu.add_item("Export user data (CSV)", export_users_flow, "e")
    menu.add_item("Export book data (JSON)", export_books_flow, "j")
    menu.add_item("Import users (JSON or CSV)", import_users_flow, "i")
    menu.add_item("Import books (JSON or CSV)", import_books_flow, "p")
    menu.add_item("Back up database now", backup_now_flow, "u")
    menu.add_item("List backup files", list_backups_flow, "a")
    menu.add_item("Restore database from backup", restore_backup_flow, "z")
    menu.add_item("View recent system log", view_logs_flow, "g")
    return menu.run()


def run_admin_menu():
    if not auth_service.is_admin:
        print_error("Administrator privileges are required.")
        return None
    user = auth_service.current_user
    menu = Menu(f"Administrator Menu - {user.name} ({user.student_id})", back_label="Logout")
    menu.add_item("User management", run_user_management, "u")
    menu.add_item("Book management", run_book_menu, "k")
    menu.add_item("Circulation management", run_circulation_menu, "c")
    menu.add_item("System statistics and charts", run_statistics_menu, "s")
    menu.add_item("Data import/export, backup and logs", run_data_menu, "d")
    menu.add_item("Regular user functions", lambda: run_user_menu(back_label="Back to administrator menu"), "r")
    return menu.run()
