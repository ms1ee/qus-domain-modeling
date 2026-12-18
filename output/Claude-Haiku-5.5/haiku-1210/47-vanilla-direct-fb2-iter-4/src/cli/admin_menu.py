"""Administrator screens: user management, circulation, statistics and data management."""
import os

from cli.book_menu import build_book_menu, show_book_details
from cli.console import (
    BackToMenu,
    Menu,
    confirm,
    pause,
    print_header,
    print_table,
    read_choice,
    read_input,
    read_password,
    read_valid,
    read_valid_password,
    show_result,
)
from cli.user_menu import build_account_menu, logout_flow
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.validators import validator

USER_COLUMNS = [("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
                ("tel", "Contact"), ("CreateTime", "Created")]


# ------------------------------------------------------------- user management
def _role(user):
    return "Administrator" if int(user.get("IsAdmin") or 0) == 1 else "Regular User"


def list_users_flow():
    print_header("All Users")
    users = user_service.get_all_users()
    for user in users:
        user["Role"] = _role(user)
    print_table(users, USER_COLUMNS)
    pause()


def view_user_flow():
    print_header("View User")
    sid = read_valid("Student ID: ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, "User not found.")
        return
    print(f"  Student ID : {user['StudentId']}")
    print(f"  Name       : {user['Name']}")
    print(f"  Role       : {_role(user)}")
    print(f"  Contact    : {user['tel'] or '-'}")
    print(f"  Created    : {user['CreateTime']}")
    print(f"  Updated    : {user['UpdateTime']}")
    pause()


def new_user_flow():
    print_header("Register a New User")
    sid = read_valid("Student ID (1-20 letters/digits): ", validator.validate_student_id)
    name = read_valid("Name (1-20 characters): ", validator.validate_name)
    password = read_valid_password("Password (6-32 characters): ")
    if read_password("Confirm password: ") != password:
        show_result(False, "Passwords do not match.")
        return
    tel = read_valid("Contact phone/email (optional): ", validator.validate_tel, optional=True)
    make_admin = confirm("Grant administrator privilege to this user?")
    ok, message = user_service.register_user(sid, name, password, tel)
    if ok and make_admin:
        user_service.set_admin_permission(sid, True)
    show_result(ok, message)


def edit_user_flow():
    print_header("Edit User Information")
    sid = read_valid("Student ID to edit: ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, "User not found.")
        return
    print(f"  Current name: {user['Name']}   contact: {user['tel'] or '-'}")
    print("  [1] Name   [2] Contact   [3] Password")
    choice = read_choice("Field to modify: ")
    if choice == "1":
        name = read_valid("New name: ", validator.validate_name)
        ok, message = user_service.update_user(sid, name=name)
    elif choice == "2":
        tel = read_valid("New contact (blank to clear): ", validator.validate_tel, optional=True)
        ok, message = user_service.update_user(sid, tel=tel or "")
    elif choice == "3":
        password = read_valid_password("New password: ")
        ok, message = user_service.update_user(sid, password=password)
    else:
        ok, message = False, "Invalid field selection."
    show_result(ok, message)


def change_permission_flow():
    print_header("Change User Permission")
    sid = read_valid("Student ID: ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, "User not found.")
        return
    print(f"  {user['StudentId']} ({user['Name']}) is currently: {_role(user)}")
    print("  [1] Grant administrator   [2] Set as regular user")
    choice = read_choice("Select: ")
    if choice not in ("1", "2"):
        show_result(False, "Invalid selection.")
        return
    make_admin = choice == "1"
    if not confirm(f"Change the role of {sid} to {'Administrator' if make_admin else 'Regular User'}?"):
        show_result(False, "Change cancelled.")
        return
    ok, message = user_service.set_admin_permission(sid, make_admin)
    show_result(ok, message)


def delete_user_flow():
    print_header("Delete a User")
    sid = read_valid("Student ID to delete: ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, "User not found.")
        return
    if not confirm(f"Are you sure you want to delete user {sid} ({user['Name']})? This cannot be undone"):
        show_result(False, "Deletion cancelled.")
        return
    ok, message = user_service.delete_user(sid)
    show_result(ok, message)


def build_user_mgmt_menu():
    return Menu("User Management", [
        ("l", "List all users", list_users_flow),
        ("v", "View user details", view_user_flow),
        ("n", "Register a new user", new_user_flow),
        ("e", "Edit user information", edit_user_flow),
        ("p", "Change user permission", change_permission_flow),
        ("x", "Delete a user", delete_user_flow),
    ])


# ---------------------------------------------------------- circulation mgmt
def active_loans_flow():
    print_header("Active Loans")
    print_table(borrow_service.get_active_loans(), [
        ("StudentId", "Student ID"), ("BookId", "Book ID"), ("BookName", "Title"),
        ("BorrowTime", "Borrowed On"), ("DueDate", "Due Date"), ("Overdue", "Overdue")])
    pause()


def overdue_loans_flow():
    print_header("Overdue Loans")
    print_table(borrow_service.get_overdue_loans(), [
        ("StudentId", "Student ID"), ("BookId", "Book ID"), ("BookName", "Title"),
        ("BorrowTime", "Borrowed On"), ("DueDate", "Due Date")])
    pause()


def reservation_queue_flow():
    print_header("Reservation Queue")
    print_table(borrow_service.get_reservation_queue(), [
        ("BookId", "Book ID"), ("BookName", "Title"), ("StudentId", "Student ID"),
        ("QueuePosition", "Queue No.")])
    pause()


def build_circulation_menu():
    return Menu("Circulation Management", [
        ("l", "View active loans", active_loans_flow),
        ("o", "View overdue loans", overdue_loans_flow),
        ("r", "View reservation queue", reservation_queue_flow),
    ])


# ----------------------------------------------------------------- statistics
def summary_flow():
    print_header("System Statistics")
    summary = stats_service.get_summary()
    print(f"  Total books        : {summary['total_books']}")
    print(f"  Total book copies  : {summary['total_copies']}")
    print(f"  Total users        : {summary['total_users']}")
    print(f"  Current loans      : {summary['active_loans']}")
    print(f"  Current reservations: {summary['reservations']}")
    print("\n  Books with insufficient stock (fewer than 3 copies):")
    print_table(summary["low_stock"], [("BookId", "Book ID"), ("BookName", "Title"),
                                       ("NumStorage", "Stock")])
    print("\n  Circulation frequency ranking:")
    print_table(summary["frequency"][:20], [("BookId", "Book ID"), ("BookName", "Title"),
                                            ("Frequency", "Times Circulated")])
    pause()


def frequency_flow():
    print_header("Circulation Frequency Ranking")
    print_table(stats_service.get_circulation_frequency(), [
        ("BookId", "Book ID"), ("BookName", "Title"), ("Frequency", "Times Circulated")])
    pause()


def low_stock_flow():
    print_header("Books with Insufficient Stock")
    print_table(stats_service.get_low_stock_books(), [
        ("BookId", "Book ID"), ("BookName", "Title"), ("NumStorage", "Stock")])
    pause()


def charts_flow():
    print_header("Generate Statistical Charts")
    paths = stats_service.generate_charts()
    if not paths:
        show_result(False, "No charts were generated (no data, or matplotlib is unavailable).")
    for path in paths:
        print(f"  Saved chart: {path}")
    if paths:
        show_result(True, f"{len(paths)} chart(s) saved to data/charts.")
    pause()


def build_stats_menu():
    return Menu("System Statistics", [
        ("s", "System summary", summary_flow),
        ("f", "Circulation frequency ranking", frequency_flow),
        ("i", "Insufficient stock list", low_stock_flow),
        ("c", "Generate statistical charts (PNG)", charts_flow),
    ])


# ----------------------------------------------------------------- data mgmt
def export_users_flow():
    ok, message = data_io_service.export_users_csv()
    show_result(ok, message)


def export_books_flow():
    ok, message = data_io_service.export_books_json()
    show_result(ok, message)


def import_flow():
    print_header("Import Data (JSON or CSV)")
    choice = read_choice("Import [1] users or [2] books: ")
    if choice not in ("1", "2"):
        show_result(False, "Invalid selection.")
        return
    path = read_input("File path (.json or .csv): ")
    if path.lower() == "b":
        raise BackToMenu()
    if not path:
        show_result(False, "A file path is required.")
        return
    if choice == "1":
        ok, message = data_io_service.import_users(path)
    else:
        ok, message = data_io_service.import_books(path)
    show_result(ok, message)


def backup_now_flow():
    path = backup_service.backup_database()
    show_result(path is not None, f"Backup created: {path}" if path else "Backup failed. See the log.")


def restore_flow():
    print_header("Restore Database from Backup")
    backups = backup_service.list_backups()
    if not backups:
        show_result(False, "No backup files were found in data/backup.")
        return
    for number, path in enumerate(backups, start=1):
        print(f"  [{number}] {os.path.basename(path)}")
    choice = read_choice("Select backup number: ")
    if not choice.isdigit() or not 1 <= int(choice) <= len(backups):
        show_result(False, "Invalid backup selection.")
        return
    if not confirm("Restoring overwrites the current database (a safety backup is made first). Continue"):
        show_result(False, "Restore cancelled.")
        return
    ok = backup_service.restore_database(backups[int(choice) - 1])
    show_result(ok, "Database restored successfully." if ok else "Restore failed. See the log for details.")


def list_backups_flow():
    print_header("Backup Files")
    for path in backup_service.list_backups():
        print(f"  {path}")
    if not backup_service.list_backups():
        print("  (no backup files)")
    pause()


def view_log_flow():
    print_header("System Log (last 20 lines)")
    try:
        with open(FILE_PATHS["log_file"], "r", encoding="utf-8") as fh:
            lines = fh.readlines()[-20:]
        for line in lines:
            print("  " + line.rstrip())
    except FileNotFoundError:
        show_result(False, "Log file not found.")
    except PermissionError:
        show_result(False, "Permission denied while reading the log file.")
    except OSError as exc:
        show_result(False, f"Could not read the log file: {exc}")
    pause()


def build_data_menu():
    return Menu("Data Management and Backup", [
        ("u", "Export user data (CSV)", export_users_flow),
        ("k", "Export book data (JSON)", export_books_flow),
        ("m", "Import data (JSON or CSV)", import_flow),
        ("n", "Back up database now", backup_now_flow),
        ("r", "Restore database from backup", restore_flow),
        ("g", "List backup files", list_backups_flow),
        ("l", "View system log", view_log_flow),
    ])


# ---------------------------------------------------------------- admin menu
def build_admin_menu():
    return Menu("Administrator Menu", [
        ("u", "User management", lambda: build_user_mgmt_menu().run()),
        ("k", "Book management", lambda: build_book_menu().run()),
        ("c", "Circulation management", lambda: build_circulation_menu().run()),
        ("t", "System statistics", lambda: build_stats_menu().run()),
        ("d", "Data management and backup", lambda: build_data_menu().run()),
        ("a", "My account (borrow, return, reserve, query)", lambda: build_account_menu().run()),
        ("x", "Log out", logout_flow),
    ])
</antml_placeholder>
