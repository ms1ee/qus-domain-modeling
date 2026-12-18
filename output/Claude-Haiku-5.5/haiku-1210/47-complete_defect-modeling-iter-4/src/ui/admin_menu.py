"""Administrator main menu and its circulation, statistics, data and backup submenus."""
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from ui.admin_book_menu import run_book_management
from ui.admin_user_menu import run_user_management
from ui.console import (
    ask_valid, confirm, ensure_admin, print_error, print_header, print_message, print_table,
)
from ui.menu import Menu
from ui.user_menu import borrow_flow, reserve_flow, return_flow, run_user_menu
from utils.validators import validator
from config import settings


def _on_behalf(flow):
    sid = ask_valid("Student ID of the reader", validator.validate_student_id)
    if sid is None:
        return
    flow(sid)


def list_active_loans():
    loans = borrow_service.get_all_active_loans()
    rows = [{"sid": l.student_id, "book_id": l.book_id, "title": l.book_name or "-",
             "borrow": l.borrow_time, "due": l.due_date or "-",
             "status": "OVERDUE" if l.is_overdue else "On loan"} for l in loans]
    print(f"Active loans: {len(loans)}")
    print_table(rows, [("sid", "Student ID"), ("book_id", "Book ID"), ("title", "Title"),
                       ("borrow", "Borrow Date"), ("due", "Due Date"), ("status", "Status")])


def run_circulation_management():
    if not ensure_admin():
        return
    Menu("CIRCULATION MANAGEMENT", [
        ("1", "b", "Borrow on behalf of a reader", lambda: _on_behalf(borrow_flow)),
        ("2", "r", "Return on behalf of a reader", lambda: _on_behalf(return_flow)),
        ("3", "v", "Reserve on behalf of a reader", lambda: _on_behalf(reserve_flow)),
        ("4", "a", "List all active loans", list_active_loans),
    ], back_label="Back", back_shortcut="x").run()


def show_summary():
    summary = stats_service.get_summary()
    print_header("SYSTEM SUMMARY")
    print(f"Total books          : {summary['total_books']}")
    print(f"Total users          : {summary['total_users']}")
    print(f"Current loans        : {summary['active_loans']}")
    print(f"Current reservations : {summary['active_reservations']}")


def show_low_stock():
    rows = stats_service.get_low_stock_books()
    print_header(f"BOOKS WITH INSUFFICIENT STOCK (fewer than {settings.LOW_STOCK_THRESHOLD})")
    print_table(rows, [("book_name", "Title"), ("book_id", "Book ID"),
                       ("num_storage", "Current Stock")])


def show_frequency():
    rows = stats_service.get_circulation_frequency()
    print_header("CIRCULATION FREQUENCY (sorted)")
    print_table(rows, [("book_id", "Book ID"), ("book_name", "Title"), ("times", "Times Borrowed")])


def generate_charts_ui():
    paths = stats_service.generate_charts()
    if not paths:
        print_error("No charts were generated (no data, or matplotlib is unavailable).")
        return
    for path in paths:
        print_message(True, f"Chart saved: {path}")


def run_statistics():
    if not ensure_admin():
        return
    Menu("SYSTEM STATISTICS", [
        ("1", "s", "Summary of books, users, loans and reservations", show_summary),
        ("2", "l", "Books with insufficient stock", show_low_stock),
        ("3", "f", "Circulation frequency ranking", show_frequency),
        ("4", "c", "Generate statistical charts (PNG)", generate_charts_ui),
    ], back_label="Back", back_shortcut="x").run()


def _optional_path(label):
    value = ask_valid(f"{label} [empty for default location]", validator.validate_file_path,
                      allow_empty=True)
    return value


def import_users_ui():
    path = ask_valid("Path to user file (.json or .csv)", validator.validate_file_path)
    if path is None:
        return
    ok, message = data_io_service.import_users(path)
    print_message(ok, message)


def import_books_ui():
    path = ask_valid("Path to book file (.json or .csv)", validator.validate_file_path)
    if path is None:
        return
    ok, message = data_io_service.import_books(path)
    print_message(ok, message)


def export_users_ui():
    path = _optional_path("Output CSV path")
    if path is None:
        return
    result = data_io_service.export_users_csv(path or None)
    if result:
        print_message(True, f"Users exported to {result} (passwords are not exported).")
    else:
        print_message(False, "User export failed. Check the path and permissions.")


def export_books_ui():
    path = _optional_path("Output JSON path")
    if path is None:
        return
    result = data_io_service.export_books_json(path or None)
    if result:
        print_message(True, f"Books exported to {result}.")
    else:
        print_message(False, "Book export failed. Check the path and permissions.")


def run_data_management():
    if not ensure_admin():
        return
    Menu("DATA IMPORT / EXPORT", [
        ("1", "i", "Import users (JSON/CSV)", import_users_ui),
        ("2", "b", "Import books (JSON/CSV)", import_books_ui),
        ("3", "u", "Export users (CSV)", export_users_ui),
        ("4", "k", "Export books (JSON)", export_books_ui),
    ], back_label="Back", back_shortcut="x").run()


def backup_now():
    path = backup_service.backup_database()
    if path:
        print_message(True, f"Backup created: {path}")
    else:
        print_message(False, "Backup failed. See logs/system.log.")


def list_backups():
    backups = backup_service.list_backups()
    print_header("AVAILABLE BACKUPS")
    if not backups:
        print("  (no backups found)")
    for path in backups:
        print(f"  {path}")


def restore_backup():
    path = ask_valid("Path to backup file (.db)", validator.validate_file_path)
    if path is None:
        return
    if not confirm("Restoring replaces the current database. Continue?"):
        print("Restore cancelled.")
        return
    ok = backup_service.restore_database(path)
    print_message(ok, "Database restored successfully." if ok
                  else "Restore failed. Check the backup file and permissions.")


def auto_backup_status():
    state = "running" if backup_service.is_auto_backup_running() else "stopped"
    print(f"Automatic backup is {state} (interval: "
          f"{settings.AUTO_BACKUP_INTERVAL_SECONDS // 3600} hour(s)).")


def run_backup_management():
    if not ensure_admin():
        return
    Menu("BACKUP AND RECOVERY", [
        ("1", "b", "Back up database now", backup_now),
        ("2", "l", "List backups", list_backups),
        ("3", "r", "Restore from backup", restore_backup),
        ("4", "a", "Automatic backup status", auto_backup_status),
    ], back_label="Back", back_shortcut="x").run()


def run_admin_menu():
    """Administrator main menu. Requires the logged-in user to be an administrator."""
    if not auth_service.is_admin():
        print_error("Permission denied: administrator privileges are required.")
        return
    user = auth_service.current_user
    Menu(f"ADMINISTRATOR MENU - {user.name} ({user.student_id})", [
        ("1", "u", "User management", run_user_management),
        ("2", "b", "Book management", run_book_management),
        ("3", "c", "Circulation management", run_circulation_management),
        ("4", "s", "System statistics and charts", run_statistics),
        ("5", "d", "Data import / export", run_data_management),
        ("6", "k", "Backup and recovery", run_backup_management),
        ("7", "f", "Regular user functions", lambda: run_user_menu(back_label="Back")),
    ], back_label="Logout", back_shortcut="x").run()
