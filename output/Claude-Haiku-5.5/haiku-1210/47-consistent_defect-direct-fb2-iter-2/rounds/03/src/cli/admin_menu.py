"""Administrator menus: user management, circulation, statistics and data management."""
import os

from cli import user_menu
from cli.book_menu import QUEUE_COLUMNS, book_admin_menu
from cli.console import (
    MenuOption, admin_only, ask, collect_fields, confirm, print_rows, run_menu, show_result,
)
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.statistics_service import statistics_service
from services.user_service import user_service
from utils.backup import backup_manager
from utils.chart_generator import chart_generator
from utils.data_io import data_io
from utils.validators import validator

USER_COLUMNS = [
    ("StudentId", "Student ID", 14), ("Name", "Name", 16), ("Role", "Role", 14),
    ("tel", "Contact", 20), ("CreateTime", "Created", 19),
]
LOAN_COLUMNS = [
    ("StudentId", "Student ID", 12), ("Name", "Name", 12), ("BookId", "Book ID", 12),
    ("BookName", "Title", 22), ("BorrowTime", "Borrowed", 11), ("DueDate", "Due", 11),
    ("Status", "Status", 9),
]
LOW_STOCK_COLUMNS = [("BookId", "Book ID", 14), ("BookName", "Title", 30), ("NumStorage", "Stock", 8)]
CIRCULATION_COLUMNS = [("BookId", "Book ID", 14), ("BookName", "Title", 30), ("Times", "Times borrowed", 14)]


def _with_roles(users):
    for user in users:
        user["Role"] = "Administrator" if user["IsAdmin"] else "Regular user"
    return users


# ----- user management --------------------------------------------------------
@admin_only
def list_users_flow():
    print_rows(_with_roles(user_service.get_all_users()), USER_COLUMNS)


@admin_only
def find_user_flow():
    sid = ask("Student ID", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, "User not found.")
        return
    print_rows(_with_roles([user]), USER_COLUMNS)


@admin_only
def update_user_flow():
    sid = ask("Student ID of the user to update", validator.validate_student_id)
    if sid is None:
        return
    if user_service.get_user_by_id(sid) is None:
        show_result(False, "User not found.")
        return
    print("Press Enter to keep the current value.")
    values = collect_fields([
        ("name", "New name", validator.validate_name, True),
        ("tel", "New contact", validator.validate_tel, True),
        ("password", "New password (6-40 characters)", validator.validate_password, True, True),
    ])
    if values is None:
        return
    ok, msg = user_service.update_user(
        sid,
        name=values["name"] or None,
        password=values["password"] or None,
        tel=values["tel"] if values["tel"] else None,
    )
    show_result(ok, msg)


@admin_only
def set_privilege_flow():
    sid = ask("Student ID", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, "User not found.")
        return
    print(f"Current role of {sid}: {'Administrator' if user['IsAdmin'] else 'Regular user'}")
    flag = ask("Enter 1 to grant administrator, 0 to make a regular user",
               lambda v: (v in ("0", "1"), "Enter 0 or 1."))
    if flag is None:
        return
    ok, msg = user_service.set_admin(sid, flag == "1")
    show_result(ok, msg)


@admin_only
def delete_user_flow():
    sid = ask("Student ID to delete", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, "User not found.")
        return
    if sid == auth_service.current_user["StudentId"]:
        show_result(False, "You cannot delete the account you are logged in with.")
        return
    if not confirm(f"Delete user '{user['Name']}' ({sid})?"):
        print("Deletion cancelled.")
        return
    ok, msg = user_service.delete_user(sid)
    show_result(ok, msg)


@admin_only
def user_management_menu():
    run_menu(
        "User Management",
        [
            MenuOption("List all users", list_users_flow, "l"),
            MenuOption("Find a user", find_user_flow, "f"),
            MenuOption("Register a new user", user_menu.register_flow, "a"),
            MenuOption("Update user information", update_user_flow, "u"),
            MenuOption("Set user privilege level", set_privilege_flow, "p"),
            MenuOption("Delete a user", delete_user_flow, "d"),
        ],
        back_label="Back",
        back_shortcut="b",
    )


# ----- circulation management -------------------------------------------------
@admin_only
def list_loans_flow():
    loans = borrow_service.get_active_loans()
    print(f"{len(loans)} active loan(s).")
    print_rows(loans, LOAN_COLUMNS)


@admin_only
def overdue_flow():
    loans = borrow_service.get_overdue_loans()
    print(f"{len(loans)} overdue loan(s).")
    print_rows(loans, LOAN_COLUMNS)


@admin_only
def reservation_queue_flow():
    print_rows(borrow_service.get_reservation_queue(), QUEUE_COLUMNS + [("BookId", "Book ID", 12)])


@admin_only
def borrow_for_user_flow():
    sid = ask("Borrower's student ID", validator.validate_student_id)
    if sid is None:
        return
    user_menu.borrow_flow(sid)


@admin_only
def return_for_user_flow():
    sid = ask("Borrower's student ID", validator.validate_student_id)
    if sid is None:
        return
    user_menu.return_flow(sid)


@admin_only
def user_history_flow():
    sid = ask("Student ID", validator.validate_student_id)
    if sid is None:
        return
    user_menu.history_flow(sid)


@admin_only
def circulation_menu():
    run_menu(
        "Circulation Management",
        [
            MenuOption("List active loans", list_loans_flow, "l"),
            MenuOption("List overdue loans", overdue_flow, "o"),
            MenuOption("Reservation queues", reservation_queue_flow, "q"),
            MenuOption("Borrow a book for a user", borrow_for_user_flow, "w"),
            MenuOption("Return a book for a user", return_for_user_flow, "r"),
            MenuOption("View a user's history", user_history_flow, "h"),
        ],
        back_label="Back",
        back_shortcut="b",
    )


# ----- statistics -------------------------------------------------------------
@admin_only
def statistics_flow():
    summary = statistics_service.get_summary()
    print(f"Total books          : {summary['total_books']}")
    print(f"Total users          : {summary['total_users']}")
    print(f"Total copies         : {summary['total_copies']} "
          f"(available {summary['available_copies']}, on loan {summary['on_loan_copies']})")
    print(f"Current loans        : {summary['active_loans']}")
    print(f"Current reservations : {summary['active_reservations']}")
    print("\nInsufficient stock (fewer than 5 copies):")
    print_rows(summary["low_stock"], LOW_STOCK_COLUMNS)
    print("\nCirculation frequency (most circulated first):")
    print_rows(summary["circulation"], CIRCULATION_COLUMNS)


@admin_only
def charts_flow():
    removed = chart_generator.cleanup_old_charts()
    if removed:
        print(f"Removed {removed} outdated chart file(s).")
    paths = statistics_service.generate_charts()
    if not paths:
        show_result(False, "No charts were generated (no data, or matplotlib is not installed).")
        return
    for path in paths:
        show_result(True, f"Chart saved: {path}")


@admin_only
def statistics_menu():
    run_menu(
        "System Statistics",
        [
            MenuOption("Show statistics", statistics_flow, "s"),
            MenuOption("Generate PNG charts", charts_flow, "g"),
        ],
        back_label="Back",
        back_shortcut="b",
    )


# ----- data management --------------------------------------------------------
def _ask_export_path(default_name):
    raw = ask(f"Output file path (Enter for data/export/{default_name})",
              lambda v: (True, ""), allow_empty=True)
    if raw is None:
        return None
    return raw or os.path.join(FILE_PATHS["export_dir"], default_name)


@admin_only
def export_users_flow():
    path = _ask_export_path("users.csv")
    if path is None:
        return
    ok, msg = data_io.export_users(path)
    show_result(ok, msg)


@admin_only
def export_books_flow():
    path = _ask_export_path("books.json")
    if path is None:
        return
    ok, msg = data_io.export_books(path)
    show_result(ok, msg)


@admin_only
def import_users_flow():
    path = ask("Path of user file (.json or .csv; passwords in plain text)",
               lambda v: (bool(v), "Path cannot be empty."))
    if path is None:
        return
    ok, msg = data_io.import_users(path)
    show_result(ok, msg)


@admin_only
def import_books_flow():
    path = ask("Path of book file (.json or .csv)", lambda v: (bool(v), "Path cannot be empty."))
    if path is None:
        return
    ok, msg = data_io.import_books(path)
    show_result(ok, msg)


@admin_only
def backup_flow():
    path = backup_manager.create_backup()
    if path:
        show_result(True, f"Backup saved to {path}")
    else:
        show_result(False, "Backup failed. See logs/system.log for details.")


@admin_only
def restore_flow():
    backups = backup_manager.list_backups()
    if not backups:
        show_result(False, "No backup files found in data/backup.")
        return
    print("Available backups:")
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {os.path.basename(path)}")
    path = ask("Enter the backup file path (or its number from the list)",
               lambda v: (bool(v), "Path cannot be empty."))
    if path is None:
        return
    if path.isdigit() and 1 <= int(path) <= len(backups):
        path = backups[int(path) - 1]
    if not confirm("Restoring replaces the current database (a safety backup is taken first)."):
        print("Restore cancelled.")
        return
    ok = backup_manager.restore_backup(path)
    show_result(ok, "Database restored successfully." if ok else "Restore failed. The file may be invalid.")


@admin_only
def data_menu():
    run_menu(
        "Data Management",
        [
            MenuOption("Export users (CSV)", export_users_flow, "e"),
            MenuOption("Export books (JSON)", export_books_flow, "x"),
            MenuOption("Import users (JSON/CSV)", import_users_flow, "i"),
            MenuOption("Import books (JSON/CSV)", import_books_flow, "m"),
            MenuOption("Create database backup", backup_flow, "c"),
            MenuOption("Restore from backup", restore_flow, "r"),
        ],
        back_label="Back",
        back_shortcut="b",
    )


@admin_only
def run_admin_menu():
    run_menu(
        f"Administrator Menu - {auth_service.current_user['Name']}",
        [
            MenuOption("User management", user_management_menu, "u"),
            MenuOption("Book management", book_admin_menu, "k"),
            MenuOption("Circulation management", circulation_menu, "c"),
            MenuOption("System statistics", statistics_menu, "t"),
            MenuOption("Data import/export and backup", data_menu, "d"),
            MenuOption("Regular user functions", user_menu.run_user_menu, "f"),
        ],
        back_label="Logout",
        back_shortcut="x",
    )
