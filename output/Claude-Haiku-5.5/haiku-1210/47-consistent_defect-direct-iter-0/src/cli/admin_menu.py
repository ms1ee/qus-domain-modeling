"""Administrator main menu and its sub-menus."""
from cli.book_menu import run_book_menu
from cli.common import (MenuOption, admin_only, ask, confirm, print_header, print_table,
                        run_menu, show_result)
from cli.user_menu import build_user_options, register_flow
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
LOAN_COLUMNS = [("StudentId", "Student ID"), ("BookId", "Book ID"), ("BookName", "Title"),
                ("BorrowTime", "Borrowed"), ("DueDate", "Due date"), ("Overdue", "Overdue")]
RESERVATION_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("StudentId", "Student ID"),
                       ("QueuePosition", "Queue #"), ("RequestDate", "Requested")]


def _with_role(users):
    return [{**u, "Role": "Administrator" if int(u.get("IsAdmin") or 0) == 1 else "Regular user"}
            for u in users]


# ----- user management ------------------------------------------------------
@admin_only
def list_users_action():
    print_header("ALL USERS")
    print_table(_with_role(user_service.get_all_users()), USER_COLUMNS)


@admin_only
def view_user_action():
    sid = ask("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, "User not found.")
        return
    print_header("USER DETAILS")
    role = "Administrator" if int(user["IsAdmin"] or 0) == 1 else "Regular user"
    print(f"Student ID : {user['StudentId']}")
    print(f"Name       : {user['Name']}")
    print(f"Role       : {role}")
    print(f"Contact    : {user['tel'] or '-'}")
    print(f"Created    : {user['CreateTime']}")
    print(f"Updated    : {user['UpdateTime']}")


@admin_only
def update_user_action():
    print_header("UPDATE USER")
    sid = ask("Student ID of the user", validator.validate_student_id)
    if user_service.get_user_by_id(sid) is None:
        show_result(False, "User not found.")
        return
    print("Leave a field empty to keep its current value.")
    name = ask("New name", validator.validate_name, allow_empty=True)
    password = ask("New password", validator.validate_password, allow_empty=True, secret=True)
    tel = ask("New contact", validator.validate_tel, allow_empty=True)
    ok, msg = user_service.update_user(sid, name or None, password or None, tel or None)
    show_result(ok, msg)


@admin_only
def set_permission_action():
    print_header("MODIFY USER PERMISSION")
    sid = ask("Student ID of the user", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, "User not found.")
        return
    current = "Administrator" if int(user["IsAdmin"] or 0) == 1 else "Regular user"
    print(f"Current role of '{sid}': {current}")
    choice = ask("New role: 1 = Administrator, 0 = Regular user",
                 lambda t: (t in ("0", "1"), "Please enter 0 or 1."))
    target = choice == "1"
    if not confirm(f"Change role of '{sid}' to {'Administrator' if target else 'Regular user'}?"):
        print("Change cancelled.")
        return
    ok, msg = user_service.set_admin_flag(sid, target)
    show_result(ok, msg)


@admin_only
def delete_user_action():
    print_header("DELETE USER")
    sid = ask("Student ID of the user to delete", validator.validate_student_id)
    if user_service.get_user_by_id(sid) is None:
        show_result(False, "User not found.")
        return
    if not confirm(f"Permanently delete user '{sid}' and their past records?"):
        print("Deletion cancelled.")
        return
    ok, msg = user_service.delete_user(sid)
    show_result(ok, msg)


@admin_only
def run_user_management():
    options = [
        MenuOption("1", "l", "List all users", list_users_action),
        MenuOption("2", "d", "View user details", view_user_action),
        MenuOption("3", "n", "Register new user", register_flow),
        MenuOption("4", "u", "Update user information", update_user_action),
        MenuOption("5", "p", "Modify user permission", set_permission_action),
        MenuOption("6", "x", "Delete user", delete_user_action),
    ]
    run_menu("USER MANAGEMENT", options)


# ----- circulation ----------------------------------------------------------
@admin_only
def active_loans_action():
    print_header("ACTIVE LOANS")
    rows = borrow_service.get_active_loans()
    print(f"{len(rows)} active loan(s).")
    print_table(rows, LOAN_COLUMNS)


@admin_only
def overdue_loans_action():
    print_header("OVERDUE LOANS")
    rows = borrow_service.get_overdue_loans()
    print(f"{len(rows)} overdue loan(s).")
    print_table(rows, LOAN_COLUMNS)


@admin_only
def reservations_action():
    print_header("RESERVATION QUEUES")
    print_table(borrow_service.get_all_reservations(), RESERVATION_COLUMNS)


@admin_only
def run_circulation_menu():
    options = [
        MenuOption("1", "a", "Active loans", active_loans_action),
        MenuOption("2", "o", "Overdue loans", overdue_loans_action),
        MenuOption("3", "e", "Reservation queues", reservations_action),
    ]
    run_menu("CIRCULATION MANAGEMENT", options)


# ----- statistics -----------------------------------------------------------
@admin_only
def summary_action():
    summary = stats_service.get_summary()
    print_header("SYSTEM SUMMARY")
    print(f"Total book titles      : {summary['total_books']}")
    print(f"Total copies in stock  : {summary['total_copies']}")
    print(f"Total users            : {summary['total_users']}")
    print(f"Current loans          : {summary['current_loans']}")
    print(f"Current reservations   : {summary['reservations']}")
    print(f"Overdue loans          : {summary['overdue_loans']}")
    print(f"Low-stock titles       : {summary['low_stock_books']}")
    print("\n[Low-stock books (stock below 5)]")
    print_table(stats_service.get_low_stock_books(),
                [("BookId", "Book ID"), ("BookName", "Title"), ("NumStorage", "Stock"),
                 ("NumCanBorrow", "Available")])
    print("\n[Circulation frequency]")
    print_table(stats_service.get_circulation_frequency(),
                [("BookId", "Book ID"), ("BookName", "Title"), ("Times", "Times borrowed")])


@admin_only
def charts_action():
    paths = stats_service.generate_charts()
    if not paths:
        show_result(False, "No charts could be generated (no data or matplotlib unavailable).")
        return
    for path in paths:
        show_result(True, f"Chart saved: {path}")


@admin_only
def run_stats_menu():
    options = [
        MenuOption("1", "s", "System summary & frequency", summary_action),
        MenuOption("2", "c", "Generate charts (PNG)", charts_action),
    ]
    run_menu("SYSTEM STATISTICS", options)


# ----- backup ---------------------------------------------------------------
@admin_only
def backup_now_action():
    path = backup_service.create_backup()
    if path:
        show_result(True, f"Backup created: {path}")
    else:
        show_result(False, "Backup failed. See logs/system.log.")


@admin_only
def list_backups_action():
    print_header("BACKUP FILES")
    backups = backup_service.list_backups()
    if not backups:
        print("  (no backups found)")
    for path in backups:
        print("  " + path)


@admin_only
def restore_action():
    print_header("RESTORE FROM BACKUP")
    backups = backup_service.list_backups()
    for index, path in enumerate(backups, start=1):
        print(f"  [{index}] {path}")
    if not backups:
        show_result(False, "No backup files are available.")
        return
    name = ask("Backup file name or full path")
    if not confirm("Restoring replaces the current database. Continue?"):
        print("Restore cancelled.")
        return
    ok = backup_service.restore_backup(name)
    show_result(ok, "Database restored successfully." if ok else
                "Restore failed. Check the file and logs/system.log.")


@admin_only
def run_backup_menu():
    options = [
        MenuOption("1", "b", "Create backup now", backup_now_action),
        MenuOption("2", "l", "List backups", list_backups_action),
        MenuOption("3", "r", "Restore from backup", restore_action),
    ]
    run_menu("BACKUP & RECOVERY (automatic backups are enabled every 24 hours)", options)


# ----- data import / export -------------------------------------------------
@admin_only
def export_users_action():
    fmt = ask("Format (csv/json)", lambda t: (t.lower() in ("csv", "json"), "Enter csv or json."))
    path = data_io_service.export_users(fmt.lower())
    show_result(bool(path), f"Users exported to {path}" if path else "Export failed.")


@admin_only
def export_books_action():
    fmt = ask("Format (json/csv)", lambda t: (t.lower() in ("csv", "json"), "Enter json or csv."))
    path = data_io_service.export_books(fmt.lower())
    show_result(bool(path), f"Books exported to {path}" if path else "Export failed.")


@admin_only
def import_users_action():
    path = ask("Path to user file (.json or .csv)")
    ok, msg = data_io_service.import_users(path)
    show_result(ok, msg)


@admin_only
def import_books_action():
    path = ask("Path to book file (.json or .csv)")
    ok, msg = data_io_service.import_books(path)
    show_result(ok, msg)


@admin_only
def run_data_exchange_menu():
    print(f"Export directory: {FILE_PATHS['export_dir']}")
    options = [
        MenuOption("1", "u", "Export user data (CSV/JSON)", export_users_action),
        MenuOption("2", "b", "Export book data (JSON/CSV)", export_books_action),
        MenuOption("3", "i", "Import users (JSON/CSV)", import_users_action),
        MenuOption("4", "m", "Import books (JSON/CSV)", import_books_action),
    ]
    run_menu("DATA IMPORT / EXPORT", options)


# ----- main administrator menu ---------------------------------------------
def _logout_action():
    auth_service.logout()
    show_result(True, "You have been logged out.")
    return "back"


def run_regular_functions():
    run_menu("REGULAR USER FUNCTIONS", build_user_options())


def run_admin_menu():
    """Administrator main menu. Returns 'back' after logout."""
    if not auth_service.is_admin():
        show_result(False, "Administrator permission required.")
        return "back"
    options = [
        MenuOption("1", "u", "User management", run_user_management),
        MenuOption("2", "k", "Book management", run_book_menu),
        MenuOption("3", "c", "Circulation management", run_circulation_menu),
        MenuOption("4", "t", "System statistics & charts", run_stats_menu),
        MenuOption("5", "d", "Backup & recovery", run_backup_menu),
        MenuOption("6", "e", "Data import / export", run_data_exchange_menu),
        MenuOption("7", "r", "Regular user functions", run_regular_functions),
        MenuOption("8", "o", "Logout", _logout_action),
    ]
    name = auth_service.current_user["Name"] if auth_service.current_user else ""
    return run_menu(f"ADMINISTRATOR MENU - {name}", options)
