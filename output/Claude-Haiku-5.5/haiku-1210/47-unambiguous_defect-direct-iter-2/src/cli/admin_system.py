"""Administrator system menus: statistics and charts, data import/export, backup and recovery."""
import os

from cli.console import Menu, confirm, pause, print_header, print_key_value, print_table, prompt, show_result
from config.settings import EXPORT_DIR, DATA_DIR, FILE_PATHS, LOW_STOCK_THRESHOLD
from services.book_service import book_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.backup import backup_manager
from utils.logger import log_error


def show_statistics():
    print_header("System statistics")
    print_key_value(list(stats_service.overview().items()))
    print_header("Circulation frequency (most circulated first)")
    print_table(stats_service.circulation_frequency(), [
        ("BookId", "Book ID"), ("BookName", "Title"), ("Times", "Circulations"),
    ])
    print_header(f"Low stock books (fewer than {LOW_STOCK_THRESHOLD} copies)")
    print_table(book_service.get_low_stock_books(), [
        ("BookId", "Book ID"), ("BookName", "Title"), ("NumStorage", "Stock"),
    ])
    pause()
    return None


def generate_charts():
    print_header("Generating statistical charts")
    paths = stats_service.generate_chart_files()
    if paths:
        for path in paths:
            print(f"  Saved: {path}")
        show_result(True, f"{len(paths)} chart(s) generated in {FILE_PATHS['charts_dir']}.")
    else:
        show_result(False, "No chart was generated (no data to plot, or matplotlib is unavailable).")
    return None


def view_system_log(lines=30):
    print_header(f"Last {lines} log entries")
    try:
        with open(FILE_PATHS["log_file"], "r", encoding="utf-8") as handle:
            content = handle.readlines()[-lines:]
        for line in content:
            print("  " + line.rstrip())
        if not content:
            print("  (log is empty)")
    except FileNotFoundError:
        print("  The log file does not exist yet.")
    except (PermissionError, OSError) as exc:
        log_error("view log", str(exc))
        print(f"  Cannot read the log file: {exc}")
    pause()
    return None


def build_system_menu():
    return Menu(
        "SYSTEM STATISTICS AND CHARTS",
        [
            ("1", "i", "Statistics overview", show_statistics),
            ("2", "c", "Generate statistical charts (PNG)", generate_charts),
            ("3", "g", "View recent system log", view_system_log),
        ],
        role="admin",
    )


def _ask_path(default=None):
    hint = f" [{default}]" if default else ""
    raw = prompt(f"File path{hint} (Enter to cancel): ")
    if raw == "":
        return default if default else None
    return raw


def export_users():
    path = _ask_path(os.path.join(EXPORT_DIR, "users.csv"))
    if not path:
        return None
    ok, message = user_service.export_users(path)
    show_result(ok, message)
    return None


def export_books():
    path = _ask_path(os.path.join(EXPORT_DIR, "books.json"))
    if not path:
        return None
    ok, message = book_service.export_books(path)
    show_result(ok, message)
    return None


def import_users():
    path = _ask_path()
    if not path:
        return None
    ok, message = user_service.import_users(path)
    show_result(ok, message)
    return None


def import_books():
    path = _ask_path()
    if not path:
        return None
    ok, message = book_service.import_books(path)
    show_result(ok, message)
    return None


def build_data_menu():
    return Menu(
        "DATA IMPORT / EXPORT",
        [
            ("1", "u", "Export users (CSV)", export_users),
            ("2", "b", "Export books (JSON)", export_books),
            ("3", "i", "Import users (JSON or CSV)", import_users),
            ("4", "k", "Import books (JSON or CSV)", import_books),
        ],
        role="admin",
    )


def handle_create_backup():
    path = backup_manager.create_backup()
    if path:
        show_result(True, f"Backup saved to {path}")
    else:
        show_result(False, "Backup failed. See the system log for details.")
    return None


def handle_list_backups():
    files = backup_manager.list_backups()
    print_header("Available backups")
    print_table([{"File": os.path.basename(f), "Path": f} for f in files], [
        ("File", "File name"), ("Path", "Location"),
    ])
    pause()
    return None


def handle_restore_backup():
    files = backup_manager.list_backups()
    if not files:
        show_result(False, "No backup files were found.")
        return None
    print_header("Restore from backup")
    for index, path in enumerate(files, start=1):
        print(f"  {index:>3}. {os.path.basename(path)}")
    choice = prompt("Enter the backup number to restore (Enter to cancel): ")
    if not choice:
        return None
    if not choice.isdigit() or not (1 <= int(choice) <= len(files)):
        show_result(False, "Invalid backup number.")
        return None
    selected = files[int(choice) - 1]
    if not confirm("This will OVERWRITE the current database with the selected backup. Continue?"):
        show_result(False, "Restore cancelled.")
        return None
    ok = backup_manager.restore_backup(selected)
    show_result(ok, "Database restored successfully." if ok else "Restore failed. The database was not changed.")
    return None


def build_backup_menu():
    return Menu(
        "BACKUP AND RECOVERY",
        [
            ("1", "k", "Create a backup now", handle_create_backup),
            ("2", "l", "List backups", handle_list_backups),
            ("3", "r", "Restore from a backup", handle_restore_backup),
        ],
        role="admin",
    )
