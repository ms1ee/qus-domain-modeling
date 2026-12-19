"""Administrator system menus: statistics and charts, data import/export and backup/restore."""
import os

from cli.console import Menu, ask, ask_path, confirm, print_table
from config.settings import FILE_PATHS
from services.backup_service import backup_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from utils.chart_generator import chart_generator


# ---------- Statistics ----------

def summary_action():
    summary = stats_service.get_summary()
    print("\n-- System summary --")
    print(f"  Total book titles        : {summary['total_books']}")
    print(f"  Total copies in stock    : {summary['total_copies']}")
    print(f"  Copies available to loan : {summary['available_copies']}")
    print(f"  Total users              : {summary['total_users']}")
    print(f"  Current loans            : {summary['active_loans']}")
    print(f"  Overdue loans            : {summary['overdue_loans']}")
    print(f"  Current reservations     : {summary['reservations']}")
    return None


def low_stock_action():
    print("\n-- Books with stock below 3 --")
    print_table(stats_service.get_low_stock_books(), ["BookName", "BookId", "NumStorage"])
    return None


def frequency_action():
    print("\n-- Circulation frequency (highest first) --")
    print_table(stats_service.get_circulation_frequency(), ["BookId", "BookName", "Frequency"])
    return None


def charts_action():
    paths = chart_generator.generate_all_charts()
    if not paths:
        print("  No charts were generated.")
        return None
    print("  Charts saved as PNG files:")
    for path in paths:
        print(f"    - {path}")
    return None


def build_stats_menu():
    return Menu(
        "System Statistics",
        [
            ("s", "Summary of books, users, loans and reservations", summary_action),
            ("l", "Books with insufficient stock", low_stock_action),
            ("f", "Circulation frequency ranking", frequency_action),
            ("c", "Generate statistical charts (PNG)", charts_action),
        ],
        exit_label="Back",
    )


# ---------- Data import/export and backup ----------

def export_users_action():
    default = os.path.join(FILE_PATHS["export_dir"], "users.csv")
    path = ask_path(f"Output CSV path (Enter for {default}): ", default)
    _ok, message = data_io_service.export_users_csv(path)
    print(f"  {message}")
    return None


def export_books_action():
    default = os.path.join(FILE_PATHS["export_dir"], "books.json")
    path = ask_path(f"Output JSON path (Enter for {default}): ", default)
    _ok, message = data_io_service.export_books_json(path)
    print(f"  {message}")
    return None


def import_books_action():
    path = ask_path("Input file (.json or .csv): ")
    _ok, message = data_io_service.import_books(path)
    print(f"  {message}")
    return None


def import_users_action():
    path = ask_path("Input file (.json or .csv): ")
    _ok, message = data_io_service.import_users(path)
    print(f"  {message}")
    return None


def backup_now_action():
    path = backup_service.create_backup()
    if path:
        print(f"  Backup created: {path}")
    else:
        print("  Backup failed. See logs/system.log for details.")
    return None


def list_backups_action():
    backups = backup_service.list_backups()
    if not backups:
        print("  No backup files found.")
    for index, path in enumerate(backups, 1):
        print(f"  {index}. {path}")
    return None


def restore_action():
    backups = backup_service.list_backups()
    if not backups:
        print("  No backup files found in data/backup.")
        return None
    for index, path in enumerate(backups, 1):
        print(f"  {index}. {os.path.basename(path)}")
    choice = ask("Enter the backup number to restore: ")
    if not choice.isdigit() or not 1 <= int(choice) <= len(backups):
        print("  Invalid backup number.")
        return None
    selected = backups[int(choice) - 1]
    if not confirm("Restoring replaces the current database contents."):
        print("  Restore cancelled.")
        return None
    if backup_service.restore_backup(selected):
        print("  Database restored successfully.")
    else:
        print("  Restore failed. The current database was not changed.")
    return None


def build_data_menu():
    return Menu(
        "Data Import/Export and Backup",
        [
            ("u", "Export user data (CSV)", export_users_action),
            ("b", "Export book data (JSON)", export_books_action),
            ("i", "Import books (JSON or CSV)", import_books_action),
            ("m", "Import users (JSON or CSV)", import_users_action),
            ("k", "Create backup now", backup_now_action),
            ("l", "List backups", list_backups_action),
            ("r", "Restore from backup", restore_action),
        ],
        exit_label="Back",
    )
