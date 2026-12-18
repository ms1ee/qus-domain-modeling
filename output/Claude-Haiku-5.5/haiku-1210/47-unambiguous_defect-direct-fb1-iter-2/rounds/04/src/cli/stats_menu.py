"""System statistics menu (administrator)."""
from cli.console import Menu, MenuItem, error, info, print_table, report, require_admin, section, success
from services.stats_service import stats_service

LOW_STOCK_COLUMNS = [
    ("BookName", "Title"),
    ("BookId", "Book ID"),
    ("NumStorage", "Stock quantity"),
]
FREQUENCY_COLUMNS = [
    ("BookId", "Book ID"),
    ("BookName", "Title"),
    ("Frequency", "Times circulated"),
]
CATEGORY_COLUMNS = [
    ("Category", "Category"),
    ("Count", "Books"),
]


def _overview():
    stats = stats_service.get_overview()
    section("System overview")
    labels = [
        ("total_books", "Total books"),
        ("total_users", "Total users"),
        ("active_loans", "Current loans"),
        ("reservations", "Current reservations"),
        ("overdue_loans", "Overdue loans"),
    ]
    for key, label in labels:
        print(f"  {label:<22}: {stats[key]}")


def _low_stock():
    rows = stats_service.get_low_stock_books()
    section(f"Books with insufficient stock (fewer than 3 copies): {len(rows)}")
    print_table(rows, LOW_STOCK_COLUMNS)


def _frequency():
    rows = stats_service.get_circulation_frequency()
    section("Circulation frequency (highest first)")
    print_table(rows, FREQUENCY_COLUMNS)


def _categories():
    rows = stats_service.get_category_distribution()
    section("Book distribution by category")
    print_table(rows, CATEGORY_COLUMNS)


def _charts():
    paths = stats_service.generate_charts()
    if not paths:
        error("No charts were generated (no data, or matplotlib is unavailable).")
        return
    section("Charts saved")
    for path in paths:
        success(f"Saved: {path}")


def run_stats_menu():
    if not require_admin():
        return
    Menu(
        "SYSTEM STATISTICS",
        [
            MenuItem("1", "o", "Overview (totals, loans, reservations)", _overview),
            MenuItem("2", "l", "Low-stock books (stock < 3)", _low_stock),
            MenuItem("3", "f", "Circulation frequency ranking", _frequency),
            MenuItem("4", "c", "Category distribution", _categories),
            MenuItem("5", "g", "Generate statistical charts (PNG)", _charts),
        ],
    ).run()
    info("Returned from statistics.")
