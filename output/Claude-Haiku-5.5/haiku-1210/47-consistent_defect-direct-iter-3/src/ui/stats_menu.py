"""System statistics menu: overview, circulation frequency, low stock and PNG charts."""
from services.stats_service import stats_service
from ui.console import choose, press_enter, print_table, run_action

FREQUENCY_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("Frequency", "Times circulated")]
LOW_STOCK_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("NumStorage", "Stock quantity")]


def _overview():
    summary = stats_service.get_summary()
    if summary is None:
        print("  Statistics are unavailable right now.")
        return
    print(f"\n  Total books          : {summary['total_books']}")
    print(f"  Total users          : {summary['total_users']}")
    print(f"  Current loans        : {summary['active_loans']}")
    print(f"  Current reservations : {summary['reservations']}")
    print(f"  Available copies     : {summary['available_copies']}")
    print(f"  Overdue items        : {summary['overdue']}")
    print(f"  Low-stock books      : {summary['low_stock']}")
    press_enter()


def _frequency():
    print_table(stats_service.get_circulation_frequency(), FREQUENCY_COLUMNS)
    press_enter()


def _low_stock():
    print("  Books with stock quantity below 5:")
    print_table(stats_service.get_low_stock_books(), LOW_STOCK_COLUMNS)
    press_enter()


def _charts():
    paths = stats_service.generate_charts()
    if not paths:
        print("  No charts were generated (no data, or matplotlib is unavailable).")
    for path in paths:
        print(f"  Chart saved: {path}")
    press_enter()


def run_statistics():
    while True:
        choice = choose("SYSTEM STATISTICS", [
            ("1", "s", "Overview"),
            ("2", "f", "Circulation frequency"),
            ("3", "l", "Low-stock books"),
            ("4", "c", "Generate charts (PNG)"),
            ("0", "b", "Back to previous menu"),
        ])
        if choice == "0":
            return
        if choice == "1":
            run_action(_overview)
        elif choice == "2":
            run_action(_frequency)
        elif choice == "3":
            run_action(_low_stock)
        elif choice == "4":
            run_action(_charts)
