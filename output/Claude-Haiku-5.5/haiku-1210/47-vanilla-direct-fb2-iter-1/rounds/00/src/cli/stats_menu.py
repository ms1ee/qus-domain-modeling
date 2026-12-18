"""Administrator statistics menu with text reports and matplotlib charts."""
from cli.console import Menu, MenuItem, print_info, print_success, print_table
from cli.permissions import require_admin
from services.stats_service import stats_service
from utils.chart_generator import chart_generator


class StatsMenu:
    def __init__(self):
        self.menu = Menu("System Statistics", [
            MenuItem("1", "o", "Overview (totals, loans, reservations)", self.overview),
            MenuItem("2", "w", "Books with insufficient stock (< 3)", self.low_stock),
            MenuItem("3", "f", "Circulation frequency ranking", self.frequency),
            MenuItem("4", "c", "Generate statistical charts (PNG)", self.charts),
            MenuItem("0", "q", "Back to administrator menu", None),
        ])

    def run(self):
        if not require_admin():
            return
        self.menu.run()

    def overview(self):
        data = stats_service.get_overview()
        print(f"  Total books          : {data['total_books']}")
        print(f"  Total users          : {data['total_users']}")
        print(f"  Current loans        : {data['active_loans']}")
        print(f"  Overdue loans        : {data['overdue_loans']}")
        print(f"  Current reservations : {data['reservations']}")
        print(f"  Low-stock books      : {data['low_stock_count']}")
        return None

    def low_stock(self):
        rows = stats_service.get_low_stock_books()
        print_table(["Book ID", "Title", "Current stock"],
                    [[r["BookId"], r["BookName"], r["NumStorage"]] for r in rows])
        return None

    def frequency(self):
        rows = stats_service.get_circulation_frequency()
        print_table(["Rank", "Book ID", "Title", "Circulations"],
                    [[i, r["BookId"], r["BookName"], r["Frequency"]] for i, r in enumerate(rows, start=1)])
        return None

    def charts(self):
        frequency = [(r["BookName"], r["Frequency"]) for r in stats_service.get_circulation_frequency()[:10]]
        categories = stats_service.get_category_distribution()
        low_stock = [(r["BookName"], r["NumStorage"]) for r in stats_service.get_low_stock_books()]
        generated = []
        for path in (
            chart_generator.bar_chart_circulation(frequency),
            chart_generator.pie_chart_categories(categories),
            chart_generator.bar_chart_low_stock(low_stock),
        ):
            if path:
                generated.append(path)
        chart_generator.cleanup_old_charts(days=30)
        if generated:
            for path in generated:
                print_success(f"Chart saved: {path}")
        else:
            print_info("No chart was generated (no data, or matplotlib is unavailable).")
        return None
