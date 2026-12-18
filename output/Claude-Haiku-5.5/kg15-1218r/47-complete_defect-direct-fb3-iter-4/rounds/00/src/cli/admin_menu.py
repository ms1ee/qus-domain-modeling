"""Administrator menu: user, book, circulation, statistics, data management, and user functions."""
from cli.console import (
    MenuItem, ask, ask_valid, ask_yes_no, pause, print_table, print_title,
    report, run_menu, show_error, show_info, show_success,
)
from cli.book_menu import run_book_management
from cli.stats_menu import run_statistics
from cli.user_menu import print_user_records, run_user_menu, show_book_status
from cli.user_mgmt_menu import run_user_management
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.validators import validator


def _path_input(prompt):
    return ask(prompt).strip().strip('"').strip("'")


# ---------- circulation management ----------
def view_active_loans_action():
    rows = borrow_service.get_all_active_loans()
    print_title("All Active Loans")
    print_table(rows, [
        ("StudentId", "Student ID"), ("BookId", "Book ID"), ("BookName", "Title"),
        ("BorrowTime", "Borrowed"), ("DueDate", "Due date"), ("Overdue", "Overdue"),
    ])
    show_info(f"{len(rows)} active loan(s).")
    pause()
    return None


def view_user_records_action():
    sid = ask_valid("Student ID: ", validator.validate_student_id)
    if user_service.get_user_by_id(sid) is None:
        show_error("User not found.")
        return None
    print_title(f"Circulation Records - {sid}")
    print_user_records(borrow_service.get_user_records(sid))
    pause()
    return None


def force_return_action():
    sid = ask_valid("Student ID: ", validator.validate_student_id)
    bid = ask_valid("Book ID: ", validator.validate_book_id)
    ok, message = borrow_service.return_book(sid, bid)
    report(ok, message)
    return None


def cancel_user_reservation_action():
    sid = ask_valid("Student ID: ", validator.validate_student_id)
    bid = ask_valid("Book ID: ", validator.validate_book_id)
    ok, message = borrow_service.cancel_reservation(sid, bid)
    report(ok, message)
    return None


def run_circulation_menu():
    if not auth_service.is_admin():
        show_error("Administrator privileges required.")
        return None
    items = [
        MenuItem("View all active loans", "l", view_active_loans_action),
        MenuItem("View a user's circulation records", "r", view_user_records_action),
        MenuItem("Book status and reservation queue", "s", lambda: show_book_status(show_borrowers=True)),
        MenuItem("Return a book on behalf of a user", "t", force_return_action),
        MenuItem("Cancel a user's reservation", "x", cancel_user_reservation_action),
    ]
    run_menu("Circulation Management", items, exit_label="Back to administrator menu")
    return None


# ---------- data management ----------
def backup_action():
    path = backup_service.create_backup()
    if path:
        show_success(f"Backup created: {path}")
    else:
        show_error("Backup failed. See logs/system.log for details.")
    return None


def restore_action():
    backups = backup_service.list_backups()
    if backups:
        print("Available backups:")
        for path in backups:
            print(f"  {path}")
    else:
        show_info("No backups found in data/backup.")
    path = _path_input("Backup file to restore (full path): ")
    if not path:
        show_error("No file path was provided.")
        return None
    if not ask_yes_no("Restoring overwrites the current database. Continue?"):
        show_info("Restore cancelled.")
        return None
    ok = backup_service.restore_backup(path)
    report(ok, "Database restored from backup." if ok else "Restore failed. Check the file and logs/system.log.")
    return None


def export_users_action():
    path = user_service.export_users_csv()
    if path:
        show_success(f"User data exported to {path}")
    else:
        show_error("Export failed. Check the directory permissions and logs/system.log.")
    return None


def export_books_action():
    path = book_service.export_books_json()
    if path:
        show_success(f"Book data exported to {path}")
    else:
        show_error("Export failed. Check the directory permissions and logs/system.log.")
    return None


def import_users_action():
    path = _path_input("Path to a .json or .csv file with user records: ")
    if not path:
        show_error("No file path was provided.")
        return None
    ok, message = user_service.import_users(path)
    report(ok, message)
    return None


def import_books_action():
    path = _path_input("Path to a .json or .csv file with book records: ")
    if not path:
        show_error("No file path was provided.")
        return None
    ok, message = book_service.import_books(path)
    report(ok, message)
    return None


def start_backup_action():
    started = backup_service.start_periodic_backup()
    if started:
        show_success("Periodic automatic backup started (saved to data/backup).")
    else:
        show_info("Periodic automatic backup is already running.")
    return None


def run_data_menu():
    if not auth_service.is_admin():
        show_error("Administrator privileges required.")
        return None
    items = [
        MenuItem("Backup database now", "b", backup_action),
        MenuItem("Restore database from backup", "r", restore_action),
        MenuItem("Export user data (CSV)", "u", export_users_action),
        MenuItem("Export book data (JSON)", "k", export_books_action),
        MenuItem("Import users (JSON/CSV)", "i", import_users_action),
        MenuItem("Import books (JSON/CSV)", "m", import_books_action),
        MenuItem("Start periodic automatic backup", "p", start_backup_action),
    ]
    run_menu("Data Management", items, exit_label="Back to administrator menu")
    return None


# ---------- administrator main menu ----------
def run_admin_menu():
    if not auth_service.is_admin():
        show_error("Administrator privileges required.")
        return None
    user = auth_service.current_user
    items = [
        MenuItem("User management", "u", run_user_management),
        MenuItem("Book management", "k", run_book_management),
        MenuItem("Circulation management", "c", run_circulation_menu),
        MenuItem("System statistics and charts", "s", run_statistics),
        MenuItem("Data management (backup/import/export)", "d", run_data_menu),
        MenuItem("Regular user functions", "x", lambda: run_user_menu(nested=True)),
    ]
    run_menu(f"Administrator Menu - {user['Name']} ({user['StudentId']})", items, exit_label="Logout")
    return None
