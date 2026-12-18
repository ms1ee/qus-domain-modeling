"""Administrator menu: user/book/circulation management, statistics, data and backup."""
from config.settings import CHART_RETENTION_DAYS
from cli.book_menu import run_book_management
from cli.menu_utils import (clean_path, confirm, ensure_logged_in, print_rows, read_valid,
                            run_menu, validate_existing_file)
from cli.user_menu import run_user_menu
from cli.user_mgmt_menu import run_user_management
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.backup import backup_manager
from utils.chart_generator import chart_generator
from utils.validators import validator

LOAN_COLUMNS = [
    ("StudentId", "Student ID", 12), ("BookId", "Book ID", 14), ("BookName", "Title", 24),
    ("BorrowTime", "Borrowed", 11), ("due_date", "Due", 11), ("status", "Status", 10),
]
RESERVATION_COLUMNS = [
    ("BookingState", "Queue #", 8), ("StudentId", "Student ID", 12),
    ("BookId", "Book ID", 14), ("BookName", "Title", 24),
]


def _circulation_loans():
    if not ensure_logged_in(admin=True):
        return
    loans = borrow_service.get_all_active_loans()
    overdue = sum(1 for loan in loans if loan["overdue"])
    print_rows(loans, LOAN_COLUMNS)
    print(f"  Overdue loans: {overdue}")


def _circulation_reservations():
    if not ensure_logged_in(admin=True):
        return
    print_rows(borrow_service.get_all_reservations(), RESERVATION_COLUMNS)


def _force_return():
    if not ensure_logged_in(admin=True):
        return
    sid = read_valid("Student ID of borrower (0 to cancel): ", validator.validate_student_id)
    if sid is None:
        return
    bid = read_valid("Book ID being returned: ", validator.validate_book_id)
    if bid is None:
        return
    ok, msg = borrow_service.return_book(sid, bid)
    print(f"  {msg}")


def _run_circulation():
    if not ensure_logged_in(admin=True):
        return
    options = [
        ("1", "List all active loans (with overdue status)", _circulation_loans),
        ("2", "List all reservation queues", _circulation_reservations),
        ("3", "Process a return on behalf of a student", _force_return),
    ]
    run_menu("CIRCULATION MANAGEMENT", options, back_label="Back to admin menu", help_topic="functions")


def _summary():
    if not ensure_logged_in(admin=True):
        return
    s = stats_service.get_summary()
    print(f"  Total books       : {s['total_books']}")
    print(f"  Total users       : {s['total_users']}")
    print(f"  Current loans     : {s['current_loans']}")
    print(f"  Current reservations: {s['current_reservations']}")


def _low_stock():
    if not ensure_logged_in(admin=True):
        return
    print("  Books with stock quantity less than 3:")
    print_rows(stats_service.get_low_stock_books(), [
        ("BookName", "Title", 28), ("BookId", "Book ID", 14), ("NumStorage", "Stock", 6),
    ])


def _frequency():
    if not ensure_logged_in(admin=True):
        return
    print("  Circulation frequency (most circulated first):")
    print_rows(stats_service.get_circulation_frequency(), [
        ("BookId", "Book ID", 14), ("BookName", "Title", 28), ("times", "Times", 6),
    ])


def _charts():
    if not ensure_logged_in(admin=True):
        return
    frequency = stats_service.get_circulation_frequency()
    distribution = stats_service.get_stock_distribution()
    categories = stats_service.get_category_distribution()
    results = [
        chart_generator.generate_circulation_bar_chart(frequency),
        chart_generator.generate_stock_pie_chart(distribution["available"], distribution["on_loan"]),
        chart_generator.generate_category_pie_chart(categories),
    ]
    saved = [path for path in results if path]
    for path in saved:
        print(f"  Chart saved: {path}")
    if not saved:
        print("  No charts were generated (no data, or matplotlib error; see logs/system.log).")


def _clean_charts():
    if not ensure_logged_in(admin=True):
        return
    removed = chart_generator.clean_old_charts(CHART_RETENTION_DAYS)
    print(f"  Removed {removed} chart file(s) older than {CHART_RETENTION_DAYS} days.")


def _run_statistics():
    if not ensure_logged_in(admin=True):
        return
    options = [
        ("1", "Summary (books, users, loans, reservations)", _summary),
        ("2", "Low-stock books (stock < 3)", _low_stock),
        ("3", "Circulation frequency ranking", _frequency),
        ("4", "Generate statistical charts (PNG)", _charts),
        ("5", "Clean outdated chart files", _clean_charts),
    ]
    run_menu("SYSTEM STATISTICS", options, back_label="Back to admin menu", help_topic="functions")


def _export_users():
    if not ensure_logged_in(admin=True):
        return
    path = data_io_service.export_users_csv()
    print(f"  User data exported to: {path}" if path else "  Export failed. See logs/system.log.")


def _import_users():
    if not ensure_logged_in(admin=True):
        return
    path = read_valid("Path to user file (.json or .csv, 0 to cancel): ", validate_existing_file)
    if path is None:
        return
    ok, msg = data_io_service.import_users(clean_path(path))
    print(f"  {msg}")


def _backup_now():
    if not ensure_logged_in(admin=True):
        return
    path = backup_manager.create_backup()
    print(f"  Backup created: {path}" if path else "  Backup failed. See logs/system.log.")


def _list_backups():
    if not ensure_logged_in(admin=True):
        return
    backups = backup_manager.list_backups()
    if not backups:
        print("  No backups found in data/backup.")
    for path in backups:
        print(f"  {path}")


def _restore():
    if not ensure_logged_in(admin=True):
        return
    backups = backup_manager.list_backups()
    if not backups:
        print("  No backups found in data/backup.")
        return
    path = read_valid("Path of backup file to restore (0 to cancel): ", validate_existing_file)
    if path is None:
        return
    if not confirm("Restoring overwrites the current database. Continue?"):
        print("  Restore cancelled.")
        return
    ok = backup_manager.restore_backup(clean_path(path))
    print("  Database restored successfully." if ok else "  Restore failed. See logs/system.log.")


def _run_data_menu():
    if not ensure_logged_in(admin=True):
        return
    options = [
        ("1", "Export user data to CSV (no passwords)", _export_users),
        ("2", "Import user data (JSON/CSV)", _import_users),
        ("3", "Create database backup now", _backup_now),
        ("4", "List backups", _list_backups),
        ("5", "Restore database from backup", _restore),
    ]
    run_menu("DATA IMPORT/EXPORT & BACKUP", options, back_label="Back to admin menu", help_topic="input")


def run_admin_menu():
    if not ensure_logged_in(admin=True):
        return
    options = [
        ("1", "User management", run_user_management),
        ("2", "Book management", run_book_management),
        ("3", "Circulation management", _run_circulation),
        ("4", "System statistics and charts", _run_statistics),
        ("5", "Data import/export and backup", _run_data_menu),
        ("6", "Regular user functions", run_user_menu),
    ]
    name = auth_service.current_user.name
    run_menu(f"ADMINISTRATOR MENU - {name}", options, back_label="Log out", help_topic="functions")
