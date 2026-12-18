"""Administrator system menus: statistics and charts, backup/recovery, import/export."""

import os

from cli.console import (
    Menu,
    MenuItem,
    confirm_action,
    pause,
    print_result,
    print_table,
    print_title,
    prompt_text,
)
from config.settings import FILE_PATHS, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.stats_service import stats_service
from services.user_service import user_service


def _require_admin() -> bool:
    if auth_service.require_admin():
        return True
    print("  Access denied: administrator privileges are required.")
    return False


def _summary() -> None:
    print_title("System Overview")
    summary = stats_service.get_summary()
    print(f"  Total books             : {summary.get('total_books', 0)}")
    print(f"  Total users             : {summary.get('total_users', 0)}")
    print(f"  Current loans           : {summary.get('active_loans', 0)}")
    print(f"  Current reservations    : {summary.get('active_reservations', 0)}")
    pause()


def _low_stock() -> None:
    print_title(f"Books With Insufficient Stock (fewer than {LOW_STOCK_THRESHOLD} copies)")
    books = stats_service.get_low_stock_books()
    print_table(["Book ID", "Title", "Current stock"], [[b.book_id, b.book_name, b.num_storage] for b in books])
    pause()


def _frequency() -> None:
    print_title("Circulation Frequency (sorted)")
    rows = stats_service.get_circulation_frequency()
    data = [[index, r["book_id"], r["book_name"], r["frequency"]] for index, r in enumerate(rows, start=1)]
    print_table(["Rank", "Book ID", "Title", "Times borrowed"], data)
    pause()


def _charts() -> None:
    print_title("Generate Statistical Charts")
    paths = stats_service.generate_charts()
    if not paths:
        print_result(False, "No circulation or category data is available for charts yet.")
        return
    print_result(True, f"{len(paths)} chart(s) saved:")
    for path in paths:
        print(f"    {path}")


def run_stats_menu() -> None:
    if not _require_admin():
        return
    Menu(
        "System Statistics",
        [
            MenuItem("o", "Overview (totals, loans, reservations)", _summary),
            MenuItem("l", "Books with insufficient stock", _low_stock),
            MenuItem("f", "Circulation frequency ranking", _frequency),
            MenuItem("c", "Generate statistical charts (PNG)", _charts),
        ],
        back_label="Back to administrator menu",
    ).run()


def _backup_now() -> None:
    path = backup_service.create_backup()
    if path:
        print_result(True, f"Backup created: {path}")
    else:
        print_result(False, "Backup failed. See the system log for details.")


def _list_backups() -> None:
    print_title("Available Backups")
    backups = backup_service.list_backups()
    print_table(["Backup file"], [[os.path.basename(path)] for path in backups])


def _restore_backup() -> None:
    print_title("Restore From Backup")
    _list_backups()
    path = prompt_text("Full path of the backup file to restore", max_length=255).strip('"')
    if not confirm_action("WARNING: Restoring replaces all current data. A safety backup is made first."):
        print("  Restore cancelled.")
        return
    ok = backup_service.restore_backup(path)
    print_result(ok, "Database restored successfully." if ok else "Restore failed. Check the file and the log.")


def _export_users() -> None:
    path = prompt_text("Output CSV path (blank for default in data/export)", required=False, max_length=255)
    ok, message = user_service.export_users_csv(path.strip('"') or None)
    print_result(ok, message)


def _export_books() -> None:
    path = prompt_text("Output path ending in .json or .csv (blank for default JSON)",
                       required=False, max_length=255)
    ok, message = book_service.export_books(path.strip('"') or None)
    print_result(ok, message)


def _import_users() -> None:
    path = prompt_text("Input file path (.json or .csv)", max_length=255).strip('"')
    ok, message = user_service.import_users(path)
    print_result(ok, message)


def _import_books() -> None:
    path = prompt_text("Input file path (.json or .csv)", max_length=255).strip('"')
    ok, message = book_service.import_books(path)
    print_result(ok, message)


def _show_logs() -> None:
    print_title("Recent System Log Entries")
    try:
        with open(FILE_PATHS["log_file"], "r", encoding="utf-8") as handle:
            lines = handle.readlines()[-20:]
        for line in lines:
            print("  " + line.rstrip())
        if not lines:
            print("  (log file is empty)")
    except (FileNotFoundError, PermissionError, OSError) as exc:
        print_result(False, f"Cannot read log file: {exc.strerror or exc}")
    pause()


def run_data_menu() -> None:
    if not _require_admin():
        return
    Menu(
        "Data Backup, Recovery and Import/Export",
        [
            MenuItem("b", "Create backup now", _backup_now),
            MenuItem("l", "List backups", _list_backups),
            MenuItem("r", "Restore from backup", _restore_backup),
            MenuItem("u", "Export users to CSV", _export_users),
            MenuItem("e", "Export books (JSON or CSV)", _export_books),
            MenuItem("i", "Import users (JSON or CSV)", _import_users),
            MenuItem("m", "Import books (JSON or CSV)", _import_books),
            MenuItem("g", "View recent system log", _show_logs),
        ],
        back_label="Back to administrator menu",
    ).run()
