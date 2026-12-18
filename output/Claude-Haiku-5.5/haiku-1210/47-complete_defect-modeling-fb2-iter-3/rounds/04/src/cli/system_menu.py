"""Administrator system tools: statistics and charts, circulation management, backups and logs."""
from config.settings import FILE_PATHS
from cli.console import (MenuItem, ask_valid, confirm, ensure_admin, print_header, print_table,
                         read_line, run_menu, show_result)
from services.borrow_service import borrow_service
from services.reservation_service import reservation_service
from services.stats_service import stats_service
from utils.backup_manager import backup_manager
from utils.logger import log_error
from utils.validators import validator


# ----- statistics -----
def _overview():
    if not ensure_admin():
        return None
    data = stats_service.get_overview()
    print_header("System Overview")
    print(f"  Total books       : {data['total_books']}")
    print(f"  Total copies      : {data['total_copies']}")
    print(f"  Total users       : {data['total_users']}")
    print(f"  Current loans     : {data['active_loans']}")
    print(f"  Reservations      : {data['reservations']}")
    return None


def _low_stock():
    if not ensure_admin():
        return None
    rows = stats_service.low_stock_books()
    print_header("Books with insufficient stock (fewer than 3 copies)")
    print_table(["Title", "Book ID", "Stock"], [[r["title"], r["book_id"], r["stock"]] for r in rows])
    return None


def _frequency():
    if not ensure_admin():
        return None
    rows = stats_service.circulation_frequency()
    print_header("Circulation frequency (highest first)")
    print_table(["Rank", "Title", "Book ID", "Borrow count"],
                [[i + 1, r["title"], r["book_id"], r["count"]] for i, r in enumerate(rows)])
    return None


def _charts():
    if not ensure_admin():
        return None
    paths = stats_service.generate_charts()
    if not paths:
        print("  [!] No charts were generated (no data or a file error occurred).")
    for path in paths:
        print(f"  [OK] Chart saved: {path}")
    return None


def run_stats_menu() -> None:
    if not ensure_admin():
        return
    items = [
        MenuItem(("1", "o"), "Overview (books, users, loans, reservations)", _overview),
        MenuItem(("2", "w"), "Books with insufficient stock", _low_stock),
        MenuItem(("3", "f"), "Circulation frequency", _frequency),
        MenuItem(("4", "g"), "Generate statistical charts (PNG)", _charts),
    ]
    run_menu("Administrator Menu > System Statistics", items)


# ----- circulation management -----
def _active_loans():
    if not ensure_admin():
        return None
    loans = borrow_service.get_all_active_loans()
    print_table(["Record", "Student ID", "Name", "Book ID", "Title", "Borrowed", "Due", "Status"],
                [[l["RecordId"], l["StudentId"], l["UserName"], l["BookId"], l["BookName"],
                  l["BorrowTime"], l["due_date"], "OVERDUE" if l["overdue"] else "On loan"] for l in loans])
    print(f"  Active loans: {len(loans)}")
    return None


def _force_return():
    if not ensure_admin():
        return None
    sid = ask_valid("Student ID (Enter to cancel): ", validator.validate_student_id, allow_cancel=True)
    if sid is None:
        return None
    book_id = ask_valid("Book ID (Enter to cancel): ", validator.validate_book_id, allow_cancel=True)
    if book_id is None:
        return None
    show_result(borrow_service.return_book(sid, book_id))
    return None


def _reservation_queue():
    if not ensure_admin():
        return None
    book_id = ask_valid("Book ID (Enter to cancel): ", validator.validate_book_id, allow_cancel=True)
    if book_id is None:
        return None
    queue = reservation_service.get_reservation_queue(book_id)
    print_table(["Queue", "Student ID", "Name"],
                [[q["BookingState"], q["StudentId"], q["Name"]] for q in queue])
    return None


def run_circulation_menu() -> None:
    if not ensure_admin():
        return
    items = [
        MenuItem(("1", "l"), "Active loans (overdue flagged)", _active_loans),
        MenuItem(("2", "r"), "Process a return for a user", _force_return),
        MenuItem(("3", "q"), "View a book's reservation queue", _reservation_queue),
    ]
    run_menu("Administrator Menu > Circulation Management", items)


# ----- backup and recovery -----
def _backup_now():
    if not ensure_admin():
        return None
    path = backup_manager.create_backup()
    if path:
        print(f"  [OK] Backup created: {path}")
    else:
        print("  [!] Backup failed. See logs/system.log.")
    return None


def _list_backups():
    if not ensure_admin():
        return None
    backups = backup_manager.list_backups()
    print_table(["No.", "Backup file"], [[i + 1, b] for i, b in enumerate(backups)])
    return None


def _restore_backup():
    if not ensure_admin():
        return None
    backups = backup_manager.list_backups()
    if not backups:
        print("  [!] No backup files found.")
        return None
    print_table(["No.", "Backup file"], [[i + 1, b] for i, b in enumerate(backups)])
    choice = ask_valid("Backup number to restore (Enter to cancel): ",
                       lambda v: (v.isdigit() and 1 <= int(v) <= len(backups), "Enter a valid backup number."),
                       allow_cancel=True)
    if choice is None:
        return None
    if not confirm("Restoring overwrites the current database (a safety backup is made first)."):
        print("  Restore cancelled.")
        return None
    ok = backup_manager.restore_backup(backups[int(choice) - 1])
    print(f"  [{'OK' if ok else 'FAILED'}] {'Database restored.' if ok else 'Restore failed.'}")
    return None


def _periodic_backup():
    if not ensure_admin():
        return None
    hours = ask_valid("Automatic backup interval in hours (Enter to cancel): ",
                      lambda v: (v.isdigit() and int(v) > 0, "Enter a positive whole number."),
                      allow_cancel=True)
    if hours is None:
        return None
    backup_manager.start_periodic_backup(int(hours) * 3600)
    print(f"  [OK] Automatic backups every {hours} hour(s) into {FILE_PATHS['backup_dir']}.")
    return None


def run_backup_menu() -> None:
    if not ensure_admin():
        return
    items = [
        MenuItem(("1", "n"), "Create a backup now", _backup_now),
        MenuItem(("2", "l"), "List backup files", _list_backups),
        MenuItem(("3", "r"), "Restore from a backup", _restore_backup),
        MenuItem(("4", "p"), "Set automatic backup interval", _periodic_backup),
    ]
    run_menu("Administrator Menu > Backup and Recovery", items)


# ----- logs -----
def show_logs():
    if not ensure_admin():
        return None
    try:
        with open(FILE_PATHS["log_file"], encoding="utf-8") as handle:
            lines = handle.readlines()
    except FileNotFoundError:
        print("  No log file has been created yet.")
        return None
    except PermissionError:
        print("  [!] Permission denied while reading the log file.")
        return None
    except OSError as exc:
        log_error("logs", str(exc))
        print("  [!] The log file could not be read.")
        return None
    print_header(f"Last 30 log entries ({FILE_PATHS['log_file']})")
    for line in lines[-30:]:
        print("  " + line.rstrip())
    return None
