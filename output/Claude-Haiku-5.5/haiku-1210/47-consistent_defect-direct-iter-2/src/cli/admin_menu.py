"""Administrator menus: user management, circulation management, statistics and data management."""
import os

from cli.book_menu import book_menu
from cli.console import ask_valid, ask_yes_no, confirm, print_header, print_table, read_input, run_menu
from cli.user_menu import register_new_account, user_menu
from config import settings
from services.backup_service import backup_service
from services.borrow_service import borrow_service
from services.data_service import data_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.validators import validator

USER_COLUMNS = [("StudentId", "Student ID"), ("Name", "Name"), ("IsAdmin", "Admin (1=yes)"),
                ("tel", "Contact"), ("CreateTime", "Created")]


# ----- user management --------------------------------------------------------
def _list_users():
    print_header("All Users")
    print_table(user_service.get_all_users(), USER_COLUMNS)


def _view_user():
    sid = ask_valid("Student ID: ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  ! User not found.")
        return
    print_table([user], USER_COLUMNS)
    circulation = borrow_service.get_user_circulation(sid)
    print(f"  Current loans: {len(circulation['borrowed'])}, reservations: "
          f"{len(circulation['reservations'])}, returned records: {len(circulation['history'])}")


def _add_user():
    register_new_account(allow_admin_choice=True)


def _update_user():
    sid = ask_valid("Student ID to update: ", validator.validate_student_id)
    if user_service.get_user_by_id(sid) is None:
        print("  ! User not found.")
        return
    name = ask_valid("New name (Enter to keep): ", validator.validate_name, required=False) or None
    password = read_input("New password (Enter to keep, min 6 characters): ")
    password = password or None
    if password is not None:
        ok, error = validator.validate_password(password)
        if not ok:
            print(f"  ! {error}")
            return
    tel_text = ask_valid("New contact (Enter to keep, '-' to clear): ", validator.validate_tel, required=False)
    tel = None
    if tel_text == "-":
        tel = ""
    elif tel_text:
        tel = tel_text
    ok, message = user_service.update_user(sid, name=name, password=password, tel=tel)
    print(f"  {message}")


def _delete_user():
    sid = ask_valid("Student ID to delete: ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  ! User not found.")
        return
    if not confirm(f"Delete user '{user['Name']}' ({sid}) and all of their circulation history?"):
        print("  Deletion cancelled.")
        return
    ok, message = user_service.delete_user(sid)
    print(f"  {message}")


def _change_permission():
    sid = ask_valid("Student ID: ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  ! User not found.")
        return
    current = "administrator" if int(user["IsAdmin"] or 0) else "regular user"
    print(f"  Current permission: {current}")
    make_admin = ask_yes_no("  Grant administrator rights? (No = regular user)")
    ok, message = user_service.set_user_role(sid, make_admin)
    print(f"  {message}")


def user_management_menu():
    run_menu("User Management", [
        ("1", "List all users", _list_users),
        ("2", "View user details", _view_user),
        ("3", "Register a new user", _add_user),
        ("4", "Update user information", _update_user),
        ("5", "Delete a user", _delete_user),
        ("6", "Change user permission", _change_permission),
    ])


# ----- circulation management -------------------------------------------------
def _list_loans():
    print_header("Current Loans")
    print_table(borrow_service.list_active_loans(), [
        ("StudentId", "Student ID"), ("BookId", "Book ID"), ("BookName", "Title"),
        ("BorrowTime", "Borrowed"), ("DueDate", "Due"), ("Status", "Status")])


def _list_queues():
    print_header("Reservation Queues")
    print_table(borrow_service.list_reservation_queues(), [
        ("BookId", "Book ID"), ("BookName", "Title"), ("QueueNumber", "Queue #"),
        ("StudentId", "Student ID"), ("RequestTime", "Requested")])


def circulation_management_menu():
    run_menu("Circulation Management", [
        ("1", "List current loans (with overdue status)", _list_loans),
        ("2", "List reservation queues", _list_queues),
        ("3", "Borrow / return / reserve on behalf of a user", user_menu),
    ])


# ----- statistics -------------------------------------------------------------
def _show_summary():
    summary = stats_service.get_summary()
    if summary is None:
        print("  ! Statistics are unavailable right now.")
        return
    print_header("System Summary")
    labels = [("Total books", "total_books"), ("Total copies in stock", "total_copies"),
              ("Total users", "total_users"), ("Current loans", "active_loans"),
              ("Active reservations", "active_reservations")]
    for label, key in labels:
        print(f"  {label:<24}: {summary[key]}")


def _show_low_stock():
    print_header(f"Books with stock below {settings.LOW_STOCK_THRESHOLD}")
    print_table(stats_service.get_low_stock_books(), [
        ("BookName", "Title"), ("BookId", "Book ID"), ("NumStorage", "Stock quantity")])


def _show_frequency():
    rows = stats_service.get_circulation_frequency()
    for rank, row in enumerate(rows, start=1):
        row["Rank"] = rank
    print_header("Circulation Frequency")
    print_table(rows, [("Rank", "#"), ("BookId", "Book ID"), ("BookName", "Title"),
                       ("times", "Circulations")])


def _generate_charts():
    paths = chart_generator.generate_statistics_charts()
    if not paths:
        print("  ! No charts were generated (no data, or a plotting error occurred).")
        return
    for path in paths:
        print(f"  Saved chart: {path}")


def stats_menu():
    run_menu("System Statistics", [
        ("1", "Summary (books, users, loans, reservations)", _show_summary),
        ("2", "Books with insufficient stock", _show_low_stock),
        ("3", "Circulation frequency ranking", _show_frequency),
        ("4", "Generate PNG charts (bar and pie)", _generate_charts),
    ])


# ----- data management --------------------------------------------------------
def _export_users():
    path = data_service.export_users_csv()
    print(f"  Users exported to: {path}" if path else "  ! Export failed. See logs/system.log.")


def _export_books():
    path = data_service.export_books_json()
    print(f"  Books exported to: {path}" if path else "  ! Export failed. See logs/system.log.")


def _import(kind):
    path = read_input("Path to a .json or .csv file: ").strip('"').strip("'")
    if not path:
        print("  ! No file path entered.")
        return
    ok, message = data_service.import_file(path, kind)
    print(f"  {message}" if ok else f"  ! {message}")


def _backup_now():
    path = backup_service.backup_database()
    print(f"  Backup saved to: {path}" if path else "  ! Backup failed. See logs/system.log.")


def _restore_backup():
    backups = backup_service.list_backups()
    if not backups:
        print(f"  No backups found in {settings.FILE_PATHS['backup_dir']}.")
        return
    for index, path in enumerate(backups, start=1):
        print(f"  [{index}] {os.path.basename(path)}")
    choice = read_input("Backup number to restore: ")
    if not choice.isdigit() or not 1 <= int(choice) <= len(backups):
        print("  ! Invalid backup number.")
        return
    if not confirm("Restoring replaces the current database (a safety backup is created first)."):
        print("  Restore cancelled.")
        return
    ok = backup_service.restore_database(backups[int(choice) - 1])
    print("  Database restored successfully." if ok else "  ! Restore failed. See logs/system.log.")


def _clear_charts():
    removed = chart_generator.clear_old_charts(30)
    print(f"  Removed {removed} chart file(s) older than 30 days.")


def _backup_status():
    print(f"  Automatic backups run every {settings.BACKUP_INTERVAL_HOURS} hour(s).")
    print(f"  Backup directory: {settings.FILE_PATHS['backup_dir']}")


def data_menu():
    run_menu("Data Management", [
        ("1", "Export users to CSV", _export_users),
        ("2", "Export books to JSON", _export_books),
        ("3", "Import users (JSON or CSV)", lambda: _import("users")),
        ("4", "Import books (JSON or CSV)", lambda: _import("books")),
        ("5", "Back up database now", _backup_now),
        ("6", "Restore database from backup", _restore_backup),
        ("7", "Remove old chart files", _clear_charts),
        ("8", "Automatic backup status", _backup_status),
    ])


# ----- administrator root menu -----------------------------------------------
def admin_menu():
    run_menu("Administrator Menu", [
        ("1", "User management", user_management_menu),
        ("2", "Book management", lambda: book_menu(is_admin=True)),
        ("3", "Circulation management", circulation_management_menu),
        ("4", "System statistics", stats_menu),
        ("5", "Data import / export / backup", data_menu),
        ("6", "Regular user functions", user_menu),
    ])
