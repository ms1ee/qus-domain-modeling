"""Administrator menu: user management, circulation, statistics, data management and logs."""
import os

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.borrow_service import annotate_loans
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui.book_menu import run_book_menu
from ui.console import (
    admin_only,
    ask,
    ask_new_password,
    ask_validated,
    confirm,
    pause,
    print_header,
    print_table,
    run_menu,
)
from ui.user_menu import run_user_menu
from utils.backup import backup_manager
from utils.chart_generator import chart_generator
from utils.validators import validator


# ---------- User management ----------

@admin_only
def _list_users():
    print_header("ALL USERS")
    users = user_service.get_all_users()
    for user in users:
        user["Role"] = "Administrator" if (user.get("IsAdmin") or 0) == 1 else "Regular user"
    print_table(users, [("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
                        ("tel", "Contact"), ("CreateTime", "Created")])
    pause()


@admin_only
def _add_user():
    print_header("ADD A USER")
    student_id = ask_validated("Student ID: ", validator.validate_student_id)
    name = ask_validated("Name (1-20 characters): ", validator.validate_name)
    password = ask_new_password()
    contact = ask_validated("Contact (phone or e-mail): ",
                            lambda v: (False, "Contact cannot be empty.") if not v.strip()
                            else validator.validate_tel(v))
    make_admin = confirm("Grant administrator privileges to this account?")
    ok, message = user_service.register_user(student_id, name, password, contact or None)
    if ok and make_admin:
        _, role_message = user_service.set_user_role(student_id, True)
        message += " " + role_message
    print(f"  {message}")
    pause()


@admin_only
def _edit_user():
    print_header("EDIT USER INFORMATION")
    student_id = ask_validated("Student ID to edit: ", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("  User not found.")
        pause()
        return
    print(f"  Editing {user['Name']} ({student_id})")
    print("  1. Name   2. Password   3. Contact")
    choice = ask("  Select field: ")
    if choice == "1":
        result = user_service.update_user(student_id, name=ask_validated("  New name: ", validator.validate_name))
    elif choice == "2":
        result = user_service.update_user(student_id, password=ask_new_password())
    elif choice == "3":
        result = user_service.update_user(
            student_id, tel=ask_validated("  New contact (blank to clear): ", validator.validate_tel, optional=True)
        )
    else:
        print("  Invalid field.")
        pause()
        return
    print(f"  {result[1]}")
    pause()


@admin_only
def _change_role():
    print_header("CHANGE USER ROLE")
    student_id = ask_validated("Student ID: ", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("  User not found.")
        pause()
        return
    is_admin = (user.get("IsAdmin") or 0) == 1
    print(f"  {user['Name']} is currently {'an administrator' if is_admin else 'a regular user'}.")
    if not confirm("Change this user's role?"):
        print("  Change cancelled.")
        pause()
        return
    ok, message = user_service.set_user_role(student_id, not is_admin)
    print(f"  {message}")
    pause()


@admin_only
def _delete_user():
    print_header("DELETE A USER")
    student_id = ask_validated("Student ID to delete: ", validator.validate_student_id)
    if student_id == auth_service.current_student_id():
        print("  You cannot delete the account you are logged in with.")
        pause()
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("  User not found.")
        pause()
        return
    if not confirm(f"Permanently delete user '{user['Name']}' ({student_id})?"):
        print("  Deletion cancelled.")
        pause()
        return
    ok, message = user_service.delete_user(student_id)
    print(f"  {message}")
    pause()


def run_user_management():
    items = [
        ("l", "List all users", _list_users),
        ("a", "Add a user", _add_user),
        ("e", "Edit user information", _edit_user),
        ("p", "Change user role (permission)", _change_role),
        ("d", "Delete a user", _delete_user),
    ]
    run_menu("USER MANAGEMENT", items)


# ---------- Circulation management ----------

@admin_only
def _active_loans():
    print_header("ACTIVE LOANS")
    rows = annotate_loans_safe(_loans())
    print_table(rows, [("StudentId", "Student ID"), ("BookId", "Book ID"), ("BookName", "Title"),
                       ("BorrowTime", "Borrowed"), ("DueDate", "Due"), ("Status", "Status")])
    pause()


def _loans():
    from services.borrow_service import borrow_service
    return borrow_service.get_all_active_loans()


def annotate_loans_safe(rows):
    return annotate_loans(rows)


@admin_only
def _overdue_loans():
    print_header("OVERDUE LOANS")
    rows = annotate_loans(stats_service.get_overdue_loans())
    print_table(rows, [("StudentId", "Student ID"), ("BookId", "Book ID"), ("BookName", "Title"),
                       ("BorrowTime", "Borrowed"), ("DueDate", "Due"), ("Status", "Status")])
    pause()


@admin_only
def _reservation_queues():
    print_header("RESERVATION QUEUES")
    from services.borrow_service import borrow_service
    rows = borrow_service.get_reservation_queue()
    print_table(rows, [("BookId", "Book ID"), ("BookName", "Title"), ("QueueNumber", "Queue No."),
                       ("StudentId", "Student ID"), ("RequestedOn", "Requested")])
    pause()


def run_circulation_management():
    items = [
        ("a", "Active loans", _active_loans),
        ("o", "Overdue loans", _overdue_loans),
        ("q", "Reservation queues", _reservation_queues),
    ]
    run_menu("CIRCULATION MANAGEMENT", items)


# ---------- Statistics ----------

@admin_only
def _summary():
    print_header("SYSTEM SUMMARY")
    s = stats_service.get_summary()
    print(f"  Total book titles     : {s['total_books']}")
    print(f"  Total book copies     : {s['total_copies']}")
    print(f"  Total users           : {s['total_users']}")
    print(f"  Current loans         : {s['current_loans']}")
    print(f"  Overdue loans         : {s['overdue_loans']}")
    print(f"  Reservations (queued) : {s['reservations']}")
    pause()


@admin_only
def _low_stock():
    from config.settings import LOW_STOCK_THRESHOLD
    print_header(f"BOOKS WITH STOCK BELOW {LOW_STOCK_THRESHOLD}")
    print_table(stats_service.get_low_stock_books(),
                [("BookName", "Title"), ("BookId", "Book ID"), ("NumStorage", "Stock")])
    pause()


@admin_only
def _frequency():
    print_header("CIRCULATION FREQUENCY")
    print_table(stats_service.get_circulation_frequency(),
                [("BookId", "Book ID"), ("BookName", "Title"), ("times", "Times borrowed")])
    pause()


@admin_only
def _bar_chart():
    rows = stats_service.get_circulation_frequency()
    data = [{"label": r["BookName"], "value": r["times"]} for r in rows[:10]]
    if not data:
        print("  No book data available for a chart.")
        pause()
        return
    path = chart_generator.generate_circulation_bar_chart(data)
    print(f"  Chart saved to: {path}" if path else "  Chart could not be generated. See logs/system.log.")
    pause()


@admin_only
def _pie_chart():
    rows = stats_service.get_category_distribution()
    data = [{"label": r["label"], "value": r["cnt"]} for r in rows]
    path = chart_generator.generate_category_pie_chart(data)
    print(f"  Chart saved to: {path}" if path else "  Chart could not be generated. See logs/system.log.")
    pause()


def run_statistics():
    items = [
        ("s", "Summary", _summary),
        ("l", "Low-stock books", _low_stock),
        ("f", "Circulation frequency ranking", _frequency),
        ("b", "Generate circulation bar chart (PNG)", _bar_chart),
        ("p", "Generate category pie chart (PNG)", _pie_chart),
    ]
    run_menu("SYSTEM STATISTICS", items)


# ---------- Data management ----------

@admin_only
def _backup_now():
    path = backup_manager.backup_database()
    print(f"  Backup created: {path}" if path else "  Backup failed. See logs/system.log.")
    pause()


@admin_only
def _restore_backup():
    print_header("RESTORE DATABASE")
    backups = backup_manager.list_backups()
    if not backups:
        print("  No backup files found in data/backup.")
        pause()
        return
    print("  Available backups (newest last):")
    for path in backups:
        print(f"    - {os.path.basename(path)}")
    chosen = ask("  Backup file name or full path (Enter = newest): ")
    if not chosen:
        path = backups[-1]
    elif os.path.isabs(chosen):
        path = chosen
    else:
        path = os.path.join(FILE_PATHS["backup_dir"], chosen)
    if not os.path.isfile(path):
        print("  Backup file not found.")
        pause()
        return
    if not confirm("Restoring replaces ALL current data with this backup."):
        print("  Restore cancelled.")
        pause()
        return
    ok = backup_manager.restore_database(path)
    print("  Restore completed successfully." if ok else "  Restore failed. See logs/system.log.")
    pause()


@admin_only
def _list_backups():
    print_header("BACKUP FILES")
    backups = backup_manager.list_backups()
    if not backups:
        print("  No backup files found.")
    for path in backups:
        print(f"  - {path}")
    pause()


def _report_export(path):
    print(f"  Exported to: {path}" if path else "  Export failed. See logs/system.log.")
    pause()


@admin_only
def _export_books():
    _report_export(data_io_service.export_books_json())


@admin_only
def _export_users():
    _report_export(data_io_service.export_users_csv())


@admin_only
def _import_books():
    print_header("IMPORT BOOKS")
    path = ask("  Path to a .json or .csv file: ")
    ok, message = data_io_service.import_books(path)
    print(f"  {message}")
    pause()


@admin_only
def _import_users():
    print_header("IMPORT USERS")
    path = ask("  Path to a .json or .csv file: ")
    ok, message = data_io_service.import_users(path)
    print(f"  {message}")
    pause()


def run_data_management():
    items = [
        ("b", "Backup database now", _backup_now),
        ("r", "Restore database from backup", _restore_backup),
        ("v", "List backup files", _list_backups),
        ("j", "Export books (JSON)", _export_books),
        ("c", "Export users (CSV)", _export_users),
        ("i", "Import books (JSON/CSV)", _import_books),
        ("m", "Import users (JSON/CSV)", _import_users),
    ]
    run_menu("DATA MANAGEMENT", items)


# ---------- System log ----------

@admin_only
def _view_log():
    print_header("LAST 30 LOG ENTRIES")
    path = FILE_PATHS["log_file"]
    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()[-30:]
    except FileNotFoundError:
        print("  The log file does not exist yet.")
        pause()
        return
    except (PermissionError, OSError) as exc:
        print(f"  Cannot read the log file: {exc}")
        pause()
        return
    for line in lines:
        print("  " + line.rstrip())
    pause()


# ---------- Administrator main menu ----------

def run_admin_menu(back_label="Logout (return to main menu)"):
    if not auth_service.is_admin():
        print("  Access denied: administrator privileges are required.")
        return
    items = [
        ("u", "User management", run_user_management),
        ("k", "Book management", run_book_menu),
        ("c", "Circulation management", run_circulation_management),
        ("t", "System statistics and charts", run_statistics),
        ("d", "Data backup, import and export", run_data_management),
        ("w", "Regular user functions", lambda: run_user_menu(back_label="Return to administrator menu")),
        ("l", "View system log", _view_log),
    ]
    run_menu(f"ADMINISTRATOR MENU - {auth_service.current_user['Name']}", items, back_label=back_label)
