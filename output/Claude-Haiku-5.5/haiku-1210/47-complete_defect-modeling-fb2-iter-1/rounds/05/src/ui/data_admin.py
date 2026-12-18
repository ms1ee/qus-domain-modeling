"""Statistics, charts, import/export and backup/restore screens for administrators."""
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from ui.console import Menu, confirm, pause, print_table, prompt, show_result
from utils.backup_manager import backup_manager


def _path_or_default(default):
    value = prompt(f"File path [{default}]: ")
    return value or default


def stats_flow():
    summary = stats_service.get_summary()
    print("\n----- System statistics -----")
    print(f"  Total books      : {summary['total_books']}")
    print(f"  Total users      : {summary['total_users']}")
    print(f"  Current loans    : {summary['active_loans']}")
    print(f"  Reservations     : {summary['reservations']}")
    print("\n  Low-stock books (fewer than 3 copies):")
    print_table(
        ["Book ID", "Title", "Stock"],
        [[r["book_id"], r["book_name"], r["stock"]] for r in stats_service.get_low_stock_books()],
    )
    print("\n  Circulation frequency (most circulated first):")
    print_table(
        ["Book ID", "Title", "Times circulated"],
        [[r["book_id"], r["book_name"], r["times"]] for r in stats_service.get_circulation_frequency()],
    )
    pause()
    return None


def charts_flow():
    paths = stats_service.generate_charts()
    if not paths:
        show_result(False, "No data available for charts, or chart generation failed.")
    for path in paths:
        show_result(True, f"Chart saved: {path}")
    pause()
    return None


def export_users_flow():
    path = _path_or_default("data/users_export.csv")
    ok = data_io_service.export_users_csv(path)
    show_result(ok, f"Users exported to {path} (passwords are never exported)." if ok else "Export failed. See log.")
    pause()
    return None


def export_books_flow():
    path = _path_or_default("data/books_export.json")
    ok = data_io_service.export_books_json(path)
    show_result(ok, f"Books exported to {path}." if ok else "Export failed. See log.")
    pause()
    return None


def import_books_flow():
    path = prompt("Path of JSON/CSV book file: ")
    if not path:
        return None
    ok, message = data_io_service.import_books(path)
    show_result(ok, message)
    pause()
    return None


def import_users_flow():
    path = prompt("Path of JSON/CSV user file: ")
    if not path:
        return None
    ok, message = data_io_service.import_users(path)
    show_result(ok, message)
    pause()
    return None


def backup_flow():
    path = backup_manager.backup()
    show_result(path is not None, f"Backup created: {path}" if path else "Backup failed. See log.")
    pause()
    return None


def restore_flow():
    backups = backup_manager.list_backups()
    if not backups:
        show_result(False, "No backup files found in data/backup.")
        pause()
        return None
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {path}")
    choice = prompt("Backup number to restore (Enter to cancel): ")
    if not choice:
        return None
    if not choice.isdigit() or not 1 <= int(choice) <= len(backups):
        show_result(False, "Invalid backup number.")
        pause()
        return None
    selected = backups[int(choice) - 1]
    if not confirm("Restoring replaces the current database (a safety backup is taken first). Continue?"):
        print("  Restore cancelled.")
        pause()
        return None
    ok = backup_manager.restore(selected)
    show_result(ok, f"Database restored from {selected}." if ok else "Restore failed. See log.")
    pause()
    return None


def build_stats_menu():
    menu = Menu("System Statistics")
    menu.add("1", "s", "Summary and rankings", stats_flow)
    menu.add("2", "c", "Generate charts (PNG)", charts_flow)
    menu.add_back()
    return menu


def build_data_menu():
    menu = Menu("Data Management")
    menu.add("1", "u", "Export users (CSV)", export_users_flow)
    menu.add("2", "k", "Export books (JSON)", export_books_flow)
    menu.add("3", "i", "Import books (JSON/CSV)", import_books_flow)
    menu.add("4", "m", "Import users (JSON/CSV)", import_users_flow)
    menu.add("5", "p", "Back up database", backup_flow)
    menu.add("6", "z", "Restore database", restore_flow)
    menu.add_back()
    return menu
