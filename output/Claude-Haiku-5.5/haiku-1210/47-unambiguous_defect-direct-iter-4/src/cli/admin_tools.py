"""Administrator tools: circulation management, statistics, data exchange and backups."""
import os

from cli.io_utils import ask, confirm, ensure_admin, print_table, prompt
from cli.menu import Menu, MenuItem
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_service import data_service
from services.stats_service import stats_service
from utils.backup import backup_manager
from utils.chart_generator import chart_generator

LOAN_COLUMNS = [
    ("StudentId", "Student ID", 12), ("Name", "Name", 14), ("BookId", "Book ID", 12),
    ("BookName", "Title", 22), ("BorrowTime", "Borrowed", 11), ("DueDate", "Due date", 11),
    ("Overdue", "Overdue", 8),
]
RESERVATION_COLUMNS = [
    ("BookId", "Book ID", 12), ("BookName", "Title", 22), ("BookingState", "Queue no.", 9),
    ("StudentId", "Student ID", 12), ("Name", "Name", 14),
]
FREQUENCY_COLUMNS = [
    ("BookId", "Book ID", 14), ("BookName", "Title", 30), ("TotalBorrows", "Times borrowed", 14),
]
LOW_STOCK_COLUMNS = [
    ("BookId", "Book ID", 14), ("BookName", "Title", 30), ("NumStorage", "Stock", 8),
    ("NumCanBorrow", "Available", 10),
]


# ----- circulation management -----------------------------------------------
def view_loans_action():
    print_table(borrow_service.get_all_active_loans(), LOAN_COLUMNS)


def view_overdue_action():
    print_table(borrow_service.get_overdue_loans(), LOAN_COLUMNS)


def view_reservations_action():
    print_table(borrow_service.get_all_reservations(), RESERVATION_COLUMNS)


def run_circulation_menu():
    if not ensure_admin():
        return
    items = [
        MenuItem("a", "View all current loans", view_loans_action),
        MenuItem("o", "View overdue loans", view_overdue_action),
        MenuItem("n", "View reservation queues", view_reservations_action),
        MenuItem("f", "Circulation frequency ranking", frequency_action),
    ]
    Menu("Circulation Management", items).run()


def frequency_action():
    print_table(stats_service.get_circulation_frequency(), FREQUENCY_COLUMNS)


# ----- statistics ------------------------------------------------------------
def overview_action():
    stats = stats_service.get_overview()
    print("\n-- System overview --")
    print(f"  Total book titles      : {stats['total_books']}")
    print(f"  Total copies in stock  : {stats['total_copies']}")
    print(f"  Copies available       : {stats['available_copies']}")
    print(f"  Registered users       : {stats['total_users']}")
    print(f"  Current loans          : {stats['active_loans']}")
    print(f"  Current reservations   : {stats['reservations']}")
    print(f"  Overdue loans          : {stats['overdue_loans']}")


def low_stock_action():
    print("\n-- Books with insufficient stock (fewer than 3 copies) --")
    print_table(book_service.get_low_stock_books(), LOW_STOCK_COLUMNS)


def charts_action():
    removed = chart_generator.remove_old_charts(max_age_days=30)
    if removed:
        print(f"Removed {removed} outdated chart file(s).")
    paths = stats_service.generate_charts()
    if not paths:
        print("No charts were generated (no data, or matplotlib is unavailable).")
        return
    print("Charts saved:")
    for path in paths:
        print(f"  {path}")


def run_statistics_menu():
    if not ensure_admin():
        return
    items = [
        MenuItem("o", "System overview", overview_action),
        MenuItem("w", "Low-stock books", low_stock_action),
        MenuItem("f", "Circulation frequency", frequency_action),
        MenuItem("c", "Generate statistical charts (PNG)", charts_action),
    ]
    Menu("System Statistics", items).run()


# ----- data import / export --------------------------------------------------
def _optional_path(label):
    value = prompt(f"{label} [Enter = default location]: ")
    return value.strip('"\'') or None


def _existing_file(value):
    path = value.strip('"\'')
    if os.path.isfile(path):
        return True, ""
    return False, f"File not found: {path}"


def export_users_action():
    _, message = data_service.export_users_csv(_optional_path("Output CSV file"))
    print(message)


def export_books_action():
    _, message = data_service.export_books_json(_optional_path("Output JSON file"))
    print(message)


def import_users_action():
    path = ask("Path to user file (.json or .csv)", _existing_file).strip('"\'')
    _, message = data_service.import_users(path)
    print(message)


def import_books_action():
    path = ask("Path to book file (.json or .csv)", _existing_file).strip('"\'')
    _, message = data_service.import_books(path)
    print(message)


def run_data_menu():
    if not ensure_admin():
        return
    items = [
        MenuItem("u", "Export users to CSV", export_users_action),
        MenuItem("j", "Export books to JSON", export_books_action),
        MenuItem("i", "Import users (JSON or CSV)", import_users_action),
        MenuItem("m", "Import books (JSON or CSV)", import_books_action),
    ]
    Menu("Data Import / Export", items).run()


# ----- backup and recovery ---------------------------------------------------
def create_backup_action():
    path = backup_manager.create_backup()
    print(f"Backup created: {path}" if path else "Backup failed. See logs/system.log for details.")


def list_backups_action():
    backups = backup_manager.list_backups()
    if not backups:
        print("No backups found in data/backup.")
        return
    for number, path in enumerate(backups, start=1):
        print(f"  {number}. {path}")


def restore_backup_action():
    backups = backup_manager.list_backups()
    if backups:
        for number, path in enumerate(backups, start=1):
            print(f"  {number}. {path}")
    choice = ask("Backup number or full file path").strip('"\'')
    path = backups[int(choice) - 1] if choice.isdigit() and 0 < int(choice) <= len(backups) else choice
    if not confirm("Restoring replaces the current database (a safety backup is made first)."):
        print("Restore cancelled.")
        return
    if backup_manager.restore_backup(path):
        print("Database restored successfully.")
    else:
        print("Restore failed: the file is missing, invalid, or could not be written.")


def run_backup_menu():
    if not ensure_admin():
        return
    items = [
        MenuItem("c", "Create backup now", create_backup_action),
        MenuItem("l", "List backups", list_backups_action),
        MenuItem("r", "Restore from backup", restore_backup_action),
    ]
    status = "running" if backup_manager.is_auto_backup_running() else "stopped"
    print(f"Automatic backups are {status} (interval: 24 hours).")
    Menu("Backup and Recovery", items).run()
