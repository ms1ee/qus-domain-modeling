"""Statistics and data management screens for administrators."""
import os

from cli.console import ask_text, confirm, print_table
from cli.menu import Menu
from services.backup_service import backup_service
from services.data_service import data_service
from services.stats_service import stats_service
from utils.chart_generator import chart_generator
from utils.validators import validator


def _existing_file(value: str) -> tuple[bool, str]:
    if not os.path.isfile(value):
        return False, "File not found. Check the path and try again."
    return True, ""


def show_overview() -> None:
    overview = stats_service.get_overview()
    labels = [
        ("Total books (titles)", "total_books"),
        ("Total copies", "total_copies"),
        ("Copies available", "available_copies"),
        ("Total users", "total_users"),
        ("Current loans", "active_loans"),
        ("Current reservations", "active_reservations"),
    ]
    print_table(["Metric", "Value"], [[label, overview[key]] for label, key in labels])


def show_low_stock() -> None:
    books = stats_service.get_insufficient_stock_books()
    print_table(
        ["Title", "Book ID", "Current stock (available)"],
        [[b.book_name, b.book_id, b.num_can_borrow] for b in books],
    )


def show_frequency() -> None:
    rows = stats_service.get_circulation_frequency()
    print_table(
        ["Rank", "Book ID", "Title", "Times circulated"],
        [[i, r["book_id"], r["book_name"], r["times"]] for i, r in enumerate(rows, 1)],
    )


def generate_charts() -> None:
    paths = chart_generator.generate_all_charts()
    if not paths:
        print("  No charts were generated (no data or matplotlib unavailable).")
        return
    print("  Charts saved:")
    for path in paths:
        print(f"    {path}")


def export_users() -> None:
    path = data_service.export_users_csv()
    print(f"  Users exported to: {path}" if path else "  Export failed. See the log for details.")


def export_books_json() -> None:
    path = data_service.export_books_json()
    print(f"  Books exported to: {path}" if path else "  Export failed. See the log for details.")


def export_books_csv() -> None:
    path = data_service.export_books_csv()
    print(f"  Books exported to: {path}" if path else "  Export failed. See the log for details.")


def import_users() -> None:
    path = ask_text("Path of the user file (.json or .csv)", _existing_file)
    _, message = data_service.import_users(path)
    print(f"  {message}")


def import_books() -> None:
    path = ask_text("Path of the book file (.json or .csv)", _existing_file)
    _, message = data_service.import_books(path)
    print(f"  {message}")


def backup_now() -> None:
    path = backup_service.create_backup()
    print(f"  Backup created: {path}" if path else "  Backup failed. See the log for details.")


def restore_flow() -> None:
    backups = backup_service.list_backups()
    if not backups:
        print("  No backup files found in data/backup.")
        return
    print_table(["No.", "Backup file"], [[i, os.path.basename(p)] for i, p in enumerate(backups, 1)])

    def valid_choice(value: str) -> tuple[bool, str]:
        if value.isdigit() and 1 <= int(value) <= len(backups):
            return True, ""
        return False, f"Enter a number between 1 and {len(backups)}."

    choice = int(ask_text("Select the backup number to restore", valid_choice))
    selected = backups[choice - 1]
    if not confirm(f"Restore the database from {os.path.basename(selected)}? Current data will be replaced."):
        print("  Restore cancelled.")
        return
    _, message = backup_service.restore_backup(selected)
    print(f"  {message}")


def run_statistics_menu() -> None:
    Menu(
        "SYSTEM STATISTICS",
        [
            ("1", "o", "Overview (totals)", show_overview),
            ("2", "i", "Books with insufficient stock", show_low_stock),
            ("3", "f", "Circulation frequency ranking", show_frequency),
            ("4", "c", "Generate statistical charts (PNG)", generate_charts),
        ],
    ).run()


def run_data_menu() -> None:
    Menu(
        "DATA MANAGEMENT",
        [
            ("1", "u", "Export users (CSV)", export_users),
            ("2", "j", "Export books (JSON)", export_books_json),
            ("3", "v", "Export books (CSV)", export_books_csv),
            ("4", "i", "Import users (JSON/CSV)", import_users),
            ("5", "m", "Import books (JSON/CSV)", import_books),
            ("6", "b", "Back up database now", backup_now),
            ("7", "r", "Restore database from backup", restore_flow),
        ],
    ).run()
