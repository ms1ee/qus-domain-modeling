"""Administrator main menu, system statistics and data import/export/backup."""

from cli.circulation_menu import user_menu, admin_circulation_menu
from cli.book_menu import book_management_menu
from cli.common import (
    ask,
    choose,
    confirm,
    print_header,
    print_result,
    print_table,
    require_admin,
    safe_action,
    not_empty,
)
from cli.user_mgmt_menu import user_management_menu
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.data_service import data_service
from services.stats_service import stats_service
from config.settings import LOW_STOCK_THRESHOLD


@safe_action
def summary_flow():
    print_header("SYSTEM STATISTICS - OVERVIEW")
    summary = stats_service.get_summary()
    print(f"  Total book titles : {summary['total_books']}")
    print(f"  Total copies      : {summary['total_copies']}")
    print(f"  Total users       : {summary['total_users']}")
    print(f"  Current loans     : {summary['active_loans']}")
    print(f"  Reservations      : {summary['reservations']}")
    print(f"\n  Books with insufficient stock (fewer than {LOW_STOCK_THRESHOLD} copies):")
    print_table(summary["low_stock"], [("BookName", "Title"), ("BookId", "Book ID"),
                                       ("NumStorage", "Stock")])


@safe_action
def frequency_flow():
    print_header("CIRCULATION FREQUENCY")
    rows = stats_service.get_circulation_frequency()
    print_table(rows, [("BookId", "Book ID"), ("BookName", "Title"), ("Times", "Circulations")])


@safe_action
def charts_flow():
    print_header("GENERATE CHARTS")
    paths = stats_service.generate_charts()
    if not paths:
        print_result(False, "No charts were generated (no data or a file error occurred).")
        return
    for path in paths:
        print(f"  Saved: {path}")
    print_result(True, f"{len(paths)} chart(s) saved in PNG format.")


def stats_menu():
    if not require_admin():
        return
    options = [("s", "Overview and low-stock books"), ("f", "Circulation frequency ranking"),
               ("g", "Generate statistical charts (PNG)")]
    actions = [summary_flow, frequency_flow, charts_flow]
    while True:
        idx = choose("SYSTEM STATISTICS", options)
        if idx is None:
            return
        actions[idx]()


@safe_action
def export_users_flow():
    path = data_service.export_users_csv(ask("Output CSV path (blank = default)", optional=True))
    print_result(path is not None, f"Users exported to {path}" if path else "Export failed (see logs).")


@safe_action
def export_books_flow():
    path = data_service.export_books_json(ask("Output JSON path (blank = default)", optional=True))
    print_result(path is not None, f"Books exported to {path}" if path else "Export failed (see logs).")


@safe_action
def import_users_flow():
    print_header("IMPORT USERS")
    path = ask("Path to a JSON or CSV file", not_empty("File path"))
    result = data_service.import_users(path)
    if result is None:
        print_result(False, "Could not read the file. Check the path and format.")
        return
    print_result(True, f"Imported {result[0]} user(s); skipped {result[1]} invalid record(s).")


@safe_action
def import_books_flow():
    print_header("IMPORT BOOKS")
    path = ask("Path to a JSON or CSV file", not_empty("File path"))
    result = data_service.import_books(path)
    if result is None:
        print_result(False, "Could not read the file. Check the path and format.")
        return
    print_result(True, f"Imported {result[0]} book(s); skipped {result[1]} invalid record(s).")


@safe_action
def backup_now_flow():
    path = backup_service.backup_database()
    print_result(path is not None, f"Backup created: {path}" if path else "Backup failed (see logs).")


@safe_action
def restore_flow():
    print_header("RESTORE FROM BACKUP")
    backups = backup_service.list_backups()
    if not backups:
        print_result(False, "No backup files found in data/backup.")
        return
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {path}")
    path = ask("Full path of the backup file to restore")
    if not confirm("Restoring overwrites the current database. Continue"):
        print_result(False, "Restore cancelled.")
        return
    ok = backup_service.restore_database(path)
    print_result(ok, "Database restored successfully." if ok else "Restore failed (see logs).")


def data_menu():
    if not require_admin():
        return
    options = [
        ("eu", "Export users (CSV)"),
        ("eb", "Export books (JSON)"),
        ("iu", "Import users (JSON/CSV)"),
        ("ib", "Import books (JSON/CSV)"),
        ("b", "Backup database now"),
        ("r", "Restore database from backup"),
    ]
    actions = [export_users_flow, export_books_flow, import_users_flow, import_books_flow,
               backup_now_flow, restore_flow]
    while True:
        idx = choose("DATA IMPORT / EXPORT AND BACKUP", options)
        if idx is None:
            return
        actions[idx]()


def admin_menu():
    """Administrator main menu."""
    if not require_admin():
        return
    options = [
        ("u", "User management"),
        ("k", "Book management"),
        ("c", "Circulation management"),
        ("s", "System statistics"),
        ("d", "Data import/export and backup"),
        ("p", "Regular user functions"),
    ]
    actions = [user_management_menu, book_management_menu, admin_circulation_menu,
               stats_menu, data_menu, user_menu]
    while True:
        name = (auth_service.current_user or {}).get("Name", "")
        idx = choose(f"ADMINISTRATOR MENU - {name}", options, back_label="Logout")
        if idx is None:
            return
        actions[idx]()
