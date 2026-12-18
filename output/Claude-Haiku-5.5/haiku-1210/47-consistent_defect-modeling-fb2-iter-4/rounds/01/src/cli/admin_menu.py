"""Administrator menu: user/book/circulation management, statistics, data and backup."""
from cli.book_menu import run_book_management
from cli.console import (
    ask,
    confirm,
    print_header,
    print_table,
    run_menu,
    show_result,
)
from cli.user_management_menu import run_user_management
from cli.user_menu import borrow_action, history_action, return_action, reserve_action, run_user_menu
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from utils.backup import backup_manager
from utils.database import init_database


def _circulation_menu():
    run_menu(
        "CIRCULATION MANAGEMENT",
        [
            ("1", "Borrow on behalf of a user", lambda: borrow_action(allow_default=False)),
            ("2", "Return a book", lambda: return_action(allow_default=False)),
            ("3", "Reserve an out-of-stock book", lambda: reserve_action(allow_default=False)),
            ("4", "View a user's circulation history", lambda: history_action(allow_default=False)),
            ("5", "List overdue loans", _overdue_action),
        ],
    )


def _overdue_action():
    loans = borrow_service.get_overdue_loans()
    print_header("OVERDUE LOANS")
    if not loans:
        print("  No overdue loans.")
        return
    print_table(
        ["Student ID", "Book ID", "Title", "Borrowed on"],
        [[r["student_id"], r["book_id"], r["book_name"] or "-", r["borrow_time"]] for r in loans],
    )


def show_statistics():
    summary = stats_service.get_summary()
    print_header("SYSTEM STATISTICS")
    print(f"  Total books       : {summary['total_books']}")
    print(f"  Total users       : {summary['total_users']}")
    print(f"  Current loans     : {summary['active_loans']}")
    print(f"  Reservations      : {summary['reservations']}")
    print(f"  Overdue loans     : {summary['overdue_loans']}")

    print("\nBooks with insufficient stock (fewer than 5 copies):")
    low = stats_service.get_low_stock_books()
    if low:
        print_table(["Book ID", "Title", "Stock"],
                    [[r["book_id"], r["book_name"], r["stock"]] for r in low])
    else:
        print("  None.")

    print("\nCirculation frequency (most borrowed first):")
    frequency = stats_service.get_circulation_frequency()
    if frequency:
        print_table(
            ["Rank", "Book ID", "Title", "Times borrowed"],
            [[i + 1, r["book_id"], r["book_name"], r["times"]] for i, r in enumerate(frequency)],
        )
    else:
        print("  No books in the catalogue.")

    charts = stats_service.generate_charts()
    print("\nCharts:")
    if charts:
        for path in charts:
            print(f"  Saved: {path}")
    else:
        print("  No chart generated (no data, or matplotlib is unavailable). See logs/system.log.")


def _export_users():
    path = data_io_service.export_users_csv()
    if path:
        show_result(True, f"Users exported to {path}")
    else:
        show_result(False, "Export failed. See logs/system.log for details.")


def _export_books():
    path = data_io_service.export_books_json()
    if path:
        show_result(True, f"Books exported to {path}")
    else:
        show_result(False, "Export failed. See logs/system.log for details.")


def _ask_file_path():
    return ask("Path to a .json or .csv file").strip('"').strip("'")


def _import_users():
    ok, msg = data_io_service.import_users(_ask_file_path())
    show_result(ok, msg)


def _import_books():
    ok, msg = data_io_service.import_books(_ask_file_path())
    show_result(ok, msg)


def _data_menu():
    run_menu(
        "DATA IMPORT / EXPORT",
        [
            ("1", "Export users to CSV", _export_users),
            ("2", "Export books to JSON", _export_books),
            ("3", "Import users (JSON or CSV)", _import_users),
            ("4", "Import books (JSON or CSV)", _import_books),
        ],
    )


def _backup_now():
    path = backup_manager.create_backup()
    show_result(bool(path), f"Backup saved to {path}" if path else "Backup failed. See logs/system.log.")


def _list_backups():
    backups = backup_manager.list_backups()
    print_header("AVAILABLE BACKUPS")
    if not backups:
        print("  No backups found in data/backup.")
        return
    for path in backups:
        print(f"  {path}")


def _restore_backup():
    _list_backups()
    path = _ask_file_path()
    if not confirm("Restoring overwrites the current database (a safety backup is made first). Continue"):
        print("  Restore cancelled.")
        return
    ok = backup_manager.restore_backup(path)
    show_result(ok, "Database restored successfully." if ok else "Restore failed. See logs/system.log.")
    if ok:
        init_database()


def _backup_menu():
    run_menu(
        "BACKUP AND RECOVERY",
        [
            ("1", "Create a backup now", _backup_now),
            ("2", "List backups", _list_backups),
            ("3", "Restore from a backup", _restore_backup),
        ],
    )


def run_admin_menu():
    """Administrator main menu. Access is verified before any option is shown."""
    if not auth_service.is_admin():
        print("  Access denied: administrator privileges are required.")
        return
    run_menu(
        f"ADMINISTRATOR MENU - {auth_service.current_user.name}",
        [
            ("1", "User management", run_user_management),
            ("2", "Book management", run_book_management),
            ("3", "Circulation management", _circulation_menu),
            ("4", "System statistics and charts", show_statistics),
            ("5", "Data import / export", _data_menu),
            ("6", "Backup and recovery", _backup_menu),
            ("7", "Regular user functions", run_user_menu),
        ],
    )
