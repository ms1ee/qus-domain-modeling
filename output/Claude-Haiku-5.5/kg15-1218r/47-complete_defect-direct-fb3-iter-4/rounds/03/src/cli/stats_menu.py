"""Administrator statistics and chart generation."""
from cli.console import (
    ask_yes_no, pause, print_table, print_title, run_menu, show_error, show_info, show_success,
)
from config.settings import LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from utils.chart_generator import chart_generator


def _generate_charts(stats):
    removed = chart_generator.clear_old_charts()
    if removed:
        show_info(f"Removed {removed} outdated chart file(s).")

    generated = []
    top = [row for row in stats["circulation"] if row["LoanCount"] > 0][:10]
    if top:
        path = chart_generator.save_bar_chart(
            [row["BookName"] for row in top],
            [row["LoanCount"] for row in top],
            "Top circulated books",
            "circulation_bar",
        )
        if path:
            generated.append(path)

    categories = book_service.get_category_counts()
    if categories:
        path = chart_generator.save_pie_chart(
            [row["Category"] for row in categories],
            [row["BookCount"] for row in categories],
            "Book distribution by category",
            "category_pie",
        )
        if path:
            generated.append(path)

    total = stats["total_copies"]
    if total > 0:
        available = stats["available_copies"]
        path = chart_generator.save_pie_chart(
            ["Available", "On loan"],
            [available, total - available],
            "Copy availability",
            "availability_pie",
        )
        if path:
            generated.append(path)

    if generated:
        for path in generated:
            show_success(f"Chart saved: {path}")
    else:
        show_error("No charts were generated (no data, or a chart error occurred; see logs/system.log).")


def run_statistics():
    if not auth_service.is_admin():
        show_error("Administrator privileges required.")
        return None
    stats = borrow_service.get_statistics()
    print_title("System Statistics")
    print(f"Total books          : {stats['total_books']}")
    print(f"Total users          : {stats['total_users']}")
    print(f"Total copies (stock) : {stats['total_copies']}")
    print(f"Copies available     : {stats['available_copies']}")
    print(f"Current loans        : {stats['active_loans']}")
    print(f"Current reservations : {stats['active_reservations']}")

    print_title(f"Books with insufficient stock (fewer than {LOW_STOCK_THRESHOLD} copies)")
    print_table(stats["low_stock"], [
        ("BookId", "Book ID"), ("BookName", "Title"), ("NumStorage", "Current stock"),
    ])

    print_title("Circulation frequency (sorted by circulation count)")
    print_table(stats["circulation"], [
        ("BookId", "Book ID"), ("BookName", "Title"), ("LoanCount", "Times circulated"),
    ])

    if ask_yes_no("Generate statistical charts (PNG files saved to data/charts)?"):
        _generate_charts(stats)
    pause()
    return None
