"""Administrator menus: user management, circulation, statistics and data tools."""
from cli.book_menu import run_book_management_menu, print_book_details
from cli.console import (
    ask_new_password,
    ask_update_value,
    ask_valid,
    confirm,
    current_student_id,
    print_header,
    print_message,
    print_table,
    prompt,
    require_admin,
    run_menu,
)
from cli.user_menu import collect_new_user, run_user_menu
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.statistics_service import statistics_service
from services.user_service import user_service
from utils.backup_manager import backup_manager
from utils.chart_generator import chart_generator
from utils.database import init_database
from utils.validators import validator

USER_COLUMNS = ["StudentId", "Name", "Role", "tel", "CreateTime"]


def _with_role(users):
    return [dict(u, Role="Admin" if int(u.get("IsAdmin") or 0) else "User") for u in users]


def _format_loans(items):
    return [dict(item, Overdue="YES" if item.get("Overdue") else "no") for item in items]


def list_users():
    if not require_admin():
        return
    print_table(_with_role(user_service.get_all_users()), USER_COLUMNS)


def view_user():
    if not require_admin():
        return
    sid = ask_valid("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_message(False, "User not found.")
        return
    print_header(f"User {sid}")
    print(f"  Name        : {user['Name']}")
    print(f"  Role        : {'Administrator' if int(user['IsAdmin'] or 0) else 'Regular user'}")
    print(f"  Contact     : {user['tel'] or '-'}")
    print(f"  Created     : {user['CreateTime']}")
    print(f"  Updated     : {user['UpdateTime']}")
    data = borrow_service.get_user_loans(sid)
    print(f"  Borrowed    : {len(data['borrowed'])}   Reservations: {len(data['reservations'])}")


def add_user():
    if not require_admin():
        return
    details = collect_new_user(ask_role=True)
    ok, msg = user_service.register_user(details["student_id"], details["name"], details["password"],
                                         details["tel"], is_admin=details["is_admin"])
    print_message(ok, msg)


def update_user_flow():
    if not require_admin():
        return
    sid = ask_valid("Student ID to update", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_message(False, "User not found.")
        return
    print(f"  Current name: {user['Name']}   contact: {user['tel'] or '-'}")
    name = ask_update_value("New name", validator.validate_name)
    tel = ask_update_value("New contact", validator.validate_contact)
    password = None
    if confirm("Change the password?"):
        password = ask_new_password("New password (6-20 characters)")
    ok, msg = user_service.update_user(sid, name=name, tel=tel, password=password)
    print_message(ok, msg)


def change_role_flow():
    if not require_admin():
        return
    sid = ask_valid("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_message(False, "User not found.")
        return
    currently_admin = bool(int(user["IsAdmin"] or 0))
    print(f"  {sid} is currently {'an administrator' if currently_admin else 'a regular user'}.")
    if not confirm("Change this user's administrator rights?"):
        print_message(True, "No change made.")
        return
    ok, msg = user_service.set_admin_role(sid, not currently_admin)
    print_message(ok, msg)


def delete_user_flow():
    if not require_admin():
        return
    sid = ask_valid("Student ID to delete", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_message(False, "User not found.")
        return
    print(f"  User: {user['Name']} ({sid})")
    if not confirm(f"Permanently delete user '{sid}'?"):
        print_message(True, "Deletion cancelled.")
        return
    ok, msg = user_service.delete_user(sid)
    print_message(ok, msg)


def run_user_management_menu():
    if not require_admin():
        return
    options = [
        ("l", "List all users", list_users),
        ("v", "View user details", view_user),
        ("a", "Add a user (register)", add_user),
        ("e", "Update user information", update_user_flow),
        ("p", "Change administrator rights", change_role_flow),
        ("x", "Delete a user", delete_user_flow),
    ]
    run_menu("User Management", options)


def list_active_loans():
    if not require_admin():
        return
    print_table(_format_loans(borrow_service.get_all_active_loans()),
                ["StudentId", "BookId", "BookName", "BorrowTime", "DueDate", "Overdue"])


def list_overdue_loans():
    if not require_admin():
        return
    overdue = [item for item in borrow_service.get_all_active_loans() if item.get("Overdue")]
    print_table(_format_loans(overdue), ["StudentId", "BookId", "BookName", "BorrowTime", "DueDate"])


def view_queues():
    if not require_admin():
        return
    print_table(borrow_service.get_reservation_queue(),
                ["StudentId", "BookId", "BookName", "BookingState"])


def admin_return_flow():
    if not require_admin():
        return
    sid = ask_valid("Student ID", validator.validate_student_id)
    bid = ask_valid("Book ID", validator.validate_book_id)
    ok, msg = borrow_service.return_book(sid, bid)
    print_message(ok, msg)


def run_circulation_menu():
    if not require_admin():
        return
    options = [
        ("l", "View all active loans", list_active_loans),
        ("o", "List overdue loans", list_overdue_loans),
        ("v", "View reservation queues", view_queues),
        ("t", "Process a return for a user", admin_return_flow),
    ]
    run_menu("Circulation Management", options)


def show_summary():
    if not require_admin():
        return
    summary = statistics_service.get_summary()
    print_header("System summary")
    print(f"  Total books      : {summary['total_books']}")
    print(f"  Total copies     : {summary['total_copies']}")
    print(f"  Total users      : {summary['total_users']}")
    print(f"  Current loans    : {summary['active_loans']}")
    print(f"  Reservations     : {summary['reservations']}")
    print(f"  Low-stock books  : {summary['low_stock_books']}")


def show_low_stock():
    if not require_admin():
        return
    print_header("Books with insufficient stock (fewer than 3 copies)")
    print_table(statistics_service.get_low_stock_books(), ["BookId", "BookName", "NumStorage"])


def show_frequency():
    if not require_admin():
        return
    print_header("Circulation frequency (most circulated first)")
    print_table(statistics_service.get_circulation_frequency(), ["BookId", "BookName", "Frequency"])


def make_charts():
    if not require_admin():
        return
    paths = chart_generator.generate_all_charts()
    if not paths:
        print_message(False, "No charts were generated (no data, or matplotlib is unavailable).")
        return
    for path in paths:
        print_message(True, f"Chart saved: {path}")


def run_statistics_menu():
    if not require_admin():
        return
    options = [
        ("s", "Summary of totals", show_summary),
        ("w", "Low-stock books", show_low_stock),
        ("f", "Circulation frequency ranking", show_frequency),
        ("c", "Generate statistical charts (PNG)", make_charts),
    ]
    run_menu("System Statistics", options)


def export_users():
    if not require_admin():
        return
    path = prompt("Output file path (Enter for default in data/exports)")
    ok, msg = data_io_service.export_users_csv(path or None)
    print_message(ok, msg)


def export_books():
    if not require_admin():
        return
    path = prompt("Output file path (Enter for default in data/exports)")
    ok, msg = data_io_service.export_books_json(path or None)
    print_message(ok, msg)


def import_books_flow():
    if not require_admin():
        return
    path = prompt("Path to a .json or .csv book file")
    ok, msg = data_io_service.import_books(path)
    print_message(ok, msg)


def import_users_flow():
    if not require_admin():
        return
    path = prompt("Path to a .json or .csv user file")
    ok, msg = data_io_service.import_users(path)
    print_message(ok, msg)


def backup_now():
    if not require_admin():
        return
    path = backup_manager.backup_database()
    if path:
        print_message(True, f"Backup created: {path}")
    else:
        print_message(False, "Backup failed. See the log file for details.")


def list_backups_flow():
    if not require_admin():
        return
    backups = backup_manager.list_backups()
    print_header("Available backups")
    if not backups:
        print("  (no backups found in data/backup)")
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {path}")


def restore_flow():
    if not require_admin():
        return
    backups = backup_manager.list_backups()
    if not backups:
        print_message(False, "No backups are available to restore.")
        return
    list_backups_flow()
    choice = prompt("Enter the backup number to restore")
    if not choice.isdigit() or not (1 <= int(choice) <= len(backups)):
        print_message(False, "Invalid backup number.")
        return
    selected = backups[int(choice) - 1]
    if not confirm(f"Restore the database from '{selected}'? Current data will be overwritten."):
        print_message(True, "Restore cancelled.")
        return
    ok = backup_manager.restore_database(selected)
    print_message(ok, "Database restored successfully." if ok else "Restore failed. See the log file.")


def run_data_menu():
    if not require_admin():
        return
    options = [
        ("u", "Export users to CSV", export_users),
        ("j", "Export books to JSON", export_books),
        ("i", "Import books (JSON or CSV)", import_books_flow),
        ("n", "Import users (JSON or CSV)", import_users_flow),
        ("k", "Create a backup now", backup_now),
        ("r", "Restore from a backup", restore_flow),
        ("l", "List backups", list_backups_flow),
    ]
    run_menu("Data Import / Export and Backup", options)


def run_admin_menu():
    if not require_admin():
        return
    options = [
        ("u", "User management", run_user_management_menu),
        ("o", "Book management", run_book_management_menu),
        ("c", "Circulation management", run_circulation_menu),
        ("y", "System statistics", run_statistics_menu),
        ("d", "Data import/export and backup", run_data_menu),
        ("f", "Regular user functions", run_user_menu),
    ]
    name = auth_service.current_user["Name"]
    run_menu(f"Administrator Menu - {name}", options)
