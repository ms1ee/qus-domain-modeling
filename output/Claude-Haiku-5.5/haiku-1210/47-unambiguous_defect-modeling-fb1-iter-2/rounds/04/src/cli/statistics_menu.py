"""Administrator statistics: summary, low stock, circulation frequency and charts."""
from cli.console import pause, print_header, print_table
from cli.menu import Menu, MenuItem
from services.stats_service import stats_service


class StatisticsMenu:
    def __init__(self) -> None:
        self.menu = Menu(
            "SYSTEM STATISTICS",
            [
                MenuItem("1", "System summary", self._summary, "s"),
                MenuItem("2", "Low-stock books (stock < 3)", self._low_stock, "l"),
                MenuItem("3", "Circulation frequency", self._frequency, "f"),
                MenuItem("4", "Generate statistical charts (PNG)", self._charts, "c"),
            ],
            help_topic="statistics",
            admin_only=True,
        )

    def run(self) -> None:
        self.menu.run()

    def _summary(self) -> None:
        summary = stats_service.get_summary()
        print_header("SYSTEM SUMMARY")
        print(f"  Total books        : {summary['total_books']}")
        print(f"  Total users        : {summary['total_users']}")
        print(f"  Current loans      : {summary['active_loans']}")
        print(f"  Current reservations: {summary['active_reservations']}")
        print("\n  Low-stock books:")
        rows = [{"BookId": b.book_id, "BookName": b.book_name, "NumStorage": b.num_storage}
                for b in summary["low_stock"]]
        print_table(rows, [("BookId", "Book ID"), ("BookName", "Title"), ("NumStorage", "Stock")])
        pause()

    def _low_stock(self) -> None:
        from services.book_service import book_service
        print_header("LOW-STOCK BOOKS")
        rows = [{"BookId": b.book_id, "BookName": b.book_name, "NumStorage": b.num_storage}
                for b in book_service.get_low_stock_books()]
        print_table(rows, [("BookId", "Book ID"), ("BookName", "Title"), ("NumStorage", "Stock")])
        pause()

    def _frequency(self) -> None:
        print_header("CIRCULATION FREQUENCY (most circulated first)")
        print_table(stats_service.get_circulation_frequency(),
                    [("BookId", "Book ID"), ("BookName", "Title"), ("Times", "Circulations")])
        pause()

    def _charts(self) -> None:
        print_header("STATISTICAL CHARTS")
        try:
            from utils.chart_generator import chart_generator
        except ImportError as exc:
            print(f"Charts are unavailable: matplotlib could not be loaded ({exc}).")
            pause()
            return
        paths = chart_generator.generate_all_charts()
        if paths:
            print("Charts saved:")
            for path in paths:
                print(f"  {path}")
        else:
            print("No charts were generated (no data or a rendering error; see logs/system.log).")
        pause()
