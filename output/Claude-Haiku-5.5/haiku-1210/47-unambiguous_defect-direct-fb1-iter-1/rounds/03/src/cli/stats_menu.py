"""System statistics and chart generation for administrators."""
from cli.console import Menu, MenuItem, pause, print_header, print_table
from cli.help_menu import show_help_menu
from config.settings import LOW_STOCK_THRESHOLD
from services.stats_service import stats_service
from utils.chart_generator import chart_generator


def show_full_statistics():
    print_header("System Statistics")
    overview = stats_service.get_overview()
    print(f"  Total books          : {overview['total_books']}")
    print(f"  Total users          : {overview['total_users']}")
    print(f"  Current loans        : {overview['active_loans']}")
    print(f"  Current reservations : {overview['reservations']}")

    print(f"\n-- Low stock books (fewer than {LOW_STOCK_THRESHOLD} copies) --")
    print_table(stats_service.get_low_stock_books(LOW_STOCK_THRESHOLD),
                [("BookId", "Book ID"), ("BookName", "Title"), ("NumStorage", "Stock quantity")])

    print("\n-- Circulation frequency (highest first) --")
    print_table(stats_service.get_circulation_frequency(),
                [("BookId", "Book ID"), ("BookName", "Title"), ("Frequency", "Borrow records")])
    pause()


def generate_charts_action():
    print_header("Statistical Charts")
    print("Generating charts (saved as PNG in data/charts)...")
    paths = chart_generator.generate_all_charts()
    if paths:
        for path in paths:
            print(f"  Saved: {path}")
    else:
        print("No charts were generated.")
    pause()


def run_stats_menu():
    menu = Menu(
        "SYSTEM STATISTICS",
        [
            MenuItem("1", "s", "Full statistics report", show_full_statistics),
            MenuItem("2", "g", "Generate statistical charts", generate_charts_action),
        ],
        back_label="Back to administrator menu",
        back_shortcut="b",
        help_callback=show_help_menu,
    )
    menu.run()
