"""Administrator system statistics and chart generation."""
from cli.console import Menu, banner, pause, print_table
from services.statistics_service import statistics_service
from utils.chart_generator import chart_generator


def summary_flow():
    banner("SYSTEM SUMMARY")
    summary = statistics_service.get_summary()
    print(f"Total book titles         : {summary['total_books']}")
    print(f"Total copies in stock     : {summary['total_copies']}")
    print(f"Total registered users    : {summary['total_users']}")
    print(f"Current loans             : {summary['active_loans']}")
    print(f"Current reservations      : {summary['reservations']}")
    pause()


def low_stock_flow():
    banner("INSUFFICIENT STOCK (fewer than 3 copies)")
    print_table(["Book ID", "Title", "Current Stock"],
                [[r["BookId"], r["BookName"], r["NumStorage"]]
                 for r in statistics_service.get_low_stock_books()])
    pause()


def frequency_flow():
    banner("CIRCULATION FREQUENCY (most circulated first)")
    rows = statistics_service.get_circulation_frequency()
    print_table(["Rank", "Book ID", "Title", "Times Circulated"],
                [[index, r["BookId"], r["BookName"], r["times"]]
                 for index, r in enumerate(rows, start=1)])
    pause()


def charts_flow():
    banner("GENERATE STATISTICAL CHARTS")
    paths = statistics_service.create_statistics_charts()
    if paths:
        for path in paths:
            print(f"Chart saved: {path}")
    else:
        print("No charts were generated (no data or a chart error occurred).")
    removed = chart_generator.clear_old_charts()
    if removed:
        print(f"Removed {removed} outdated chart file(s).")
    pause()


def statistics_menu():
    menu = Menu(
        "SYSTEM STATISTICS",
        [
            ("s", "System summary", summary_flow),
            ("l", "Books with insufficient stock", low_stock_flow),
            ("f", "Circulation frequency ranking", frequency_flow),
            ("c", "Generate charts (PNG)", charts_flow),
        ],
        help_topic="admin",
    )
    return menu.run()
