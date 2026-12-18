"""System statistics menu (administrators)."""
from config.settings import LOW_STOCK_THRESHOLD
from cli.menu import Menu, MenuItem, pause, print_error, print_header, print_info, print_success, require_admin
from services.stats_service import stats_service


def overview_flow():
    summary = stats_service.get_summary()
    print_header("SYSTEM OVERVIEW")
    print(f"  Total books            : {summary['total_books']}")
    print(f"  Total users            : {summary['total_users']}")
    print(f"  Current loans          : {summary['active_loans']}")
    print(f"  Current reservations   : {summary['reservations']}")
    pause()
    return None


def low_stock_flow():
    rows = stats_service.get_low_stock_books(LOW_STOCK_THRESHOLD)
    print_header(f"LOW-STOCK BOOKS (stock below {LOW_STOCK_THRESHOLD})")
    if not rows:
        print_info("No books are below the stock threshold.")
    else:
        print(f"{'Title':<34}{'Book ID':<18}{'Current stock':>14}")
        print("-" * 66)
        for row in rows:
            print(f"{str(row['BookName'])[:32]:<34}{str(row['BookId'])[:16]:<18}{row['NumStorage']:>14}")
    pause()
    return None


def frequency_flow():
    rows = stats_service.get_circulation_frequency()
    print_header("CIRCULATION FREQUENCY (most circulated first)")
    if not rows:
        print_info("No books in the catalogue.")
    else:
        print(f"{'Rank':<6}{'Title':<34}{'Book ID':<18}{'Records':>8}")
        print("-" * 66)
        for rank, row in enumerate(rows, start=1):
            print(f"{rank:<6}{str(row['book_name'])[:32]:<34}{str(row['book_id'])[:16]:<18}{row['frequency']:>8}")
    pause()
    return None


def charts_flow():
    paths = stats_service.generate_charts()
    print_header("STATISTICAL CHARTS")
    if not paths:
        print_error("No charts were generated (no circulation data or matplotlib unavailable).")
    for path in paths:
        print_success(f"Chart saved: {path}")
    pause()
    return None


def run_stats_menu():
    if not require_admin():
        return None
    menu = Menu("SYSTEM STATISTICS", [
        MenuItem("1", "o", "Overview (books, users, loans, reservations)", overview_flow),
        MenuItem("2", "l", "Low-stock books", low_stock_flow),
        MenuItem("3", "f", "Circulation frequency ranking", frequency_flow),
        MenuItem("4", "c", "Generate statistical charts (PNG)", charts_flow),
    ])
    menu.run()
    return None
