"""System statistics menu (administrator)."""

from config.settings import CHART_RETENTION_DAYS, LOW_STOCK_THRESHOLD
from services.stats_service import stats_service
from utils.chart_generator import chart_generator
from ui.console import pause, print_header, print_table
from ui.menu import MenuItem, run_menu


def run_stats_menu():
    items = [
        MenuItem("Overall statistics", _summary, "s", admin_only=True),
        MenuItem(f"Books with low stock (fewer than {LOW_STOCK_THRESHOLD} copies)", _low_stock, "l", admin_only=True),
        MenuItem("Circulation frequency ranking", _frequency, "f", admin_only=True),
        MenuItem("Generate statistical charts (PNG)", _charts, "c", admin_only=True),
        MenuItem("Clean up old chart files", _cleanup_charts, "x", admin_only=True),
    ]
    run_menu("SYSTEM STATISTICS", items, back_label="Back to previous menu")


def _summary():
    summary = stats_service.get_summary()
    print_header("OVERALL STATISTICS")
    print(f"  Total book titles     : {summary['total_books']}")
    print(f"  Total copies in stock : {summary['total_copies']}")
    print(f"  Copies available      : {summary['available_copies']}")
    print(f"  Total users           : {summary['total_users']}")
    print(f"  Current loans         : {summary['active_loans']}")
    print(f"  Current reservations  : {summary['pending_reservations']}")
    pause()


def _low_stock():
    books = stats_service.get_low_stock_books(LOW_STOCK_THRESHOLD)
    print_header(f"LOW STOCK BOOKS (fewer than {LOW_STOCK_THRESHOLD} copies)")
    rows = [[b["BookName"], b["BookId"], b["NumStorage"]] for b in books]
    print_table(["Title", "Book ID", "Current stock"], rows)
    pause()


def _frequency():
    rows_data = stats_service.get_circulation_frequency()
    print_header("CIRCULATION FREQUENCY (most borrowed first)")
    rows = [[index, r["BookName"], r["BookId"], r["times"]] for index, r in enumerate(rows_data, start=1)]
    print_table(["Rank", "Title", "Book ID", "Times borrowed"], rows)
    pause()


def _charts():
    paths = stats_service.generate_statistics_charts()
    if not paths:
        print("No charts were generated (no data, or matplotlib is unavailable). See logs/system.log.")
        return
    print("Charts saved:")
    for path in paths:
        print(f"  {path}")


def _cleanup_charts():
    removed = chart_generator.clean_old_charts(CHART_RETENTION_DAYS)
    print(f"Removed {removed} chart file(s) older than {CHART_RETENTION_DAYS} days.")
