"""Administrator menu: user/book/circulation management, statistics, data and logs."""
import os

from cli.book_menu import show_book_menu
from cli.console import MenuItem, ask_valid, confirm, print_error, print_info, print_result, print_table, print_title, print_warning, run_menu
from cli.user_management_menu import show_user_management_menu
from cli.user_menu import borrow_flow, return_flow, reserve_flow, show_user_menu
from config.settings import FILE_PATHS, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.data_service import data_service
from services.stats_service import stats_service
from utils.chart_generator import chart_generator
from utils.validators import validator


def _require_admin():
    if not auth_service.require_admin():
        print_error("Administrator privileges are required.")
        return False
    return True


# ----- circulation management ---------------------------------------------
def _ask_student(label="Student ID for this operation"):
    return ask_valid(label, validator.validate_student_id)


def _circulation_borrow():
    if not _require_admin():
        return
    sid = _ask_student()
    if sid:
        borrow_flow(sid)


def _circulation_return():
    if not _require_admin():
        return
    sid = _ask_student()
    if sid:
        return_flow(sid)


def _circulation_reserve():
    if not _require_admin():
        return
    sid = _ask_student()
    if sid:
        reserve_flow(sid)


def _show_loans(overdue_only=False):
    if not _require_admin():
        return
    title = "Overdue Loans" if overdue_only else "Active Loans"
    print_title(title)
    loans = borrow_service.get_active_loans()
    if overdue_only:
        loans = [loan for loan in loans if loan["status"] == "Overdue"]
    print_table(
        ["Student ID", "Book ID", "Title", "Borrowed on", "Due date", "Status"],
        [[l["student_id"], l["book_id"], l["book_name"], l["borrow_time"], l["due_date"], l["status"]]
         for l in loans],
    )
    print(f"  {len(loans)} record(s).")


def show_circulation_menu():
    if not _require_admin():
        return
    items = [
        MenuItem("1", "b", "Borrow a book for a user", _circulation_borrow),
        MenuItem("2", "r", "Return a book for a user", _circulation_return),
        MenuItem("3", "v", "Reserve a book for a user", _circulation_reserve),
        MenuItem("4", "l", "View active loans", lambda: _show_loans(False)),
        MenuItem("5", "o", "View overdue loans", lambda: _show_loans(True)),
    ]
    run_menu("Circulation Management", items, back_label="Return to administrator menu")


# ----- statistics -----------------------------------------------------------
def _show_summary():
    if not _require_admin():
        return
    print_title("System Summary")
    summary = stats_service.get_summary()
    if not summary:
        print_error("Statistics are unavailable right now.")
        return
    print(f"  Total book titles     : {summary['total_books']}")
    print(f"  Total copies          : {summary['total_copies']}")
    print(f"  Available copies      : {summary['available_copies']}")
    print(f"  Registered users      : {summary['total_users']}")
    print(f"  Current loans         : {summary['active_loans']}")
    print(f"  Overdue loans         : {summary['overdue_loans']}")
    print(f"  Active reservations   : {summary['active_reservations']}")


def _show_low_stock():
    if not _require_admin():
        return
    print_title(f"Insufficient Stock (fewer than {LOW_STOCK_THRESHOLD} copies)")
    rows = stats_service.low_stock_books()
    print_table(["Book ID", "Title", "Current stock"],
                [[r["book_id"], r["book_name"], r["stock"]] for r in rows])


def _show_frequency():
    if not _require_admin():
        return
    print_title("Circulation Frequency (sorted)")
    rows = stats_service.circulation_frequency()
    print_table(["Book ID", "Title", "Times borrowed"],
                [[r["book_id"], r["book_name"], r["times"]] for r in rows])


def _show_categories():
    if not _require_admin():
        return
    print_title("Books by Category")
    rows = stats_service.category_distribution()
    print_table(["Category", "Titles"], [[r["category"], r["count"]] for r in rows])


def _generate_charts():
    if not _require_admin():
        return
    print_title("Generate Statistical Charts")
    freq = stats_service.circulation_frequency(limit=10)
    bar_data = [(r["book_name"], r["times"]) for r in freq if r["times"] > 0]
    bar_path = chart_generator.bar_chart_circulation(bar_data)
    if bar_path:
        print_info(f"Bar chart saved: {bar_path}")
    cat_data = [(r["category"], r["count"]) for r in stats_service.category_distribution()]
    pie_path = chart_generator.pie_chart_category(cat_data)
    if pie_path:
        print_info(f"Pie chart saved: {pie_path}")
    removed = chart_generator.clear_old_charts(days=30)
    if removed:
        print_info(f"Removed {removed} chart file(s) older than 30 days.")


def show_statistics_menu():
    if not _require_admin():
        return
    items = [
        MenuItem("1", "s", "System summary", _show_summary),
        MenuItem("2", "w", "Low-stock books", _show_low_stock),
        MenuItem("3", "f", "Circulation frequency ranking", _show_frequency),
        MenuItem("4", "c", "Books by category", _show_categories),
        MenuItem("5", "g", "Generate charts (PNG)", _generate_charts),
    ]
    run_menu("System Statistics", items, back_label="Return to administrator menu")


# ----- data management ------------------------------------------------------
def _export_users():
    if not _require_admin():
        return
    path = data_service.export_users_csv()
    print_result(path is not None, f"Users exported to {path}" if path else "User export failed. See the log.")


def _export_books():
    if not _require_admin():
        return
    path = data_service.export_books_json()
    print_result(path is not None, f"Books exported to {path}" if path else "Book export failed. See the log.")


def _import_file():
    if not _require_admin():
        return
    print_title("Import Users or Books")
    print_info("Supported: .json and .csv files (e.g. evaluation/test_users.json).")
    path = input("File path: ").strip()
    if not path:
        print_info("Import cancelled.")
        return
    ok, message = data_service.import_file(path)
    print_result(ok, message)


def _backup_now():
    if not _require_admin():
        return
    path = data_service.backup_database()
    print_result(path is not None, f"Backup created: {path}" if path else "Backup failed. See the log.")


def _list_backups():
    if not _require_admin():
        return
    backups = data_service.list_backups()
    print_title("Available Backups")
    print_table(["#", "File"], [[i + 1, os.path.basename(p)] for i, p in enumerate(backups)])


def _restore_backup():
    if not _require_admin():
        return
    print_title("Restore From Backup")
    backups = data_service.list_backups()
    if not backups:
        print_info("No backup files found in data/backup.")
        return
    for i, path in enumerate(backups, start=1):
        print(f"  [{i}] {os.path.basename(path)}")
    choice = input("Backup number (or full file path): ").strip()
    if choice.isdigit() and 1 <= int(choice) <= len(backups):
        path = backups[int(choice) - 1]
    else:
        path = choice
    if not path:
        print_info("Restore cancelled.")
        return
    print_warning("Restoring replaces all current data. A safety backup is created first.")
    if not confirm("Restore the selected backup now?"):
        print_info("Restore cancelled.")
        return
    ok = data_service.restore_database(path)
    print_result(ok, "Database restored successfully." if ok else "Restore failed. The file may be invalid.")


def _start_periodic_backup():
    if not _require_admin():
        return
    started = data_service.start_periodic_backup()
    if started:
        print_info("Periodic backup started (every 24 hours, saved to data/backup).")
    else:
        print_info("Periodic backup is already running.")


def show_data_menu():
    if not _require_admin():
        return
    items = [
        MenuItem("1", "e", "Export users (CSV)", _export_users),
        MenuItem("2", "j", "Export books (JSON)", _export_books),
        MenuItem("3", "i", "Import users/books (JSON or CSV)", _import_file),
        MenuItem("4", "b", "Back up database now", _backup_now),
        MenuItem("5", "l", "List backups", _list_backups),
        MenuItem("6", "r", "Restore from backup", _restore_backup),
        MenuItem("7", "p", "Start periodic backup", _start_periodic_backup),
    ]
    run_menu("Data Import, Export and Backup", items, back_label="Return to administrator menu")


def show_system_log():
    if not _require_admin():
        return
    print_title("Recent System Log Entries")
    path = os.path.join(FILE_PATHS["log_dir"], "system.log")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.readlines()[-30:]
    except FileNotFoundError:
        print_info("No log file has been created yet.")
        return
    except (OSError, UnicodeDecodeError) as exc:
        print_error(f"Cannot read the log file: {exc}")
        return
    for line in lines:
        print("  " + line.rstrip())


def show_admin_menu():
    if not _require_admin():
        print_error("Administrator privileges are required.")
        return
    name = auth_service.current_user.name
    items = [
        MenuItem("1", "m", "User management", show_user_management_menu),
        MenuItem("2", "b", "Book management", show_book_menu),
        MenuItem("3", "c", "Circulation management", show_circulation_menu),
        MenuItem("4", "s", "System statistics", show_statistics_menu),
        MenuItem("5", "d", "Data import/export and backup", show_data_menu),
        MenuItem("6", "a", "My account (regular user functions)", show_user_menu),
        MenuItem("7", "n", "View system log", show_system_log),
    ]
    run_menu(f"Administrator Menu - {name}", items, back_label="Logout")
