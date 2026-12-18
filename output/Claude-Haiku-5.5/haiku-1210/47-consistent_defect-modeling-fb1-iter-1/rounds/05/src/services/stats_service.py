"""System-wide statistics and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager, safe_db
from utils.logger import log_operation


def _count(sql, params=()):
    rows = db_manager.execute_query(sql, params)
    return int(rows[0]["c"]) if rows else 0


class StatsService:
    @safe_db(lambda: {})
    def get_summary(self):
        return {
            "total_books": _count("SELECT COUNT(*) AS c FROM book"),
            "total_copies": _count("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
            "total_users": _count("SELECT COUNT(*) AS c FROM user"),
            "active_loans": _count("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "active_reservations": _count(
                "SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0 AND BorrowState = 0"),
        }

    @safe_db(lambda: [])
    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, BookName", (threshold,))

    @safe_db(lambda: [])
    def get_circulation_frequency(self):
        """Books sorted by how many times they have been borrowed (most first)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.Id) AS Times "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName")

    @safe_db(lambda: [])
    def get_category_distribution(self):
        return db_manager.execute_query(
            "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS Category, COUNT(*) AS Count "
            "FROM book GROUP BY 1 ORDER BY Count DESC")

    @safe_db(lambda: [])
    def generate_charts(self):
        """Create PNG charts in data/charts and return their paths."""
        paths = []
        distribution = self.get_category_distribution()
        if distribution:
            path = chart_generator.pie_chart([r["Category"] for r in distribution],
                                             [r["Count"] for r in distribution],
                                             "Books by Category", "category_distribution")
            if path:
                paths.append(path)
        frequency = [r for r in self.get_circulation_frequency() if r["Times"] > 0][:10]
        if frequency:
            path = chart_generator.bar_chart([str(r["BookName"])[:18] for r in frequency],
                                             [r["Times"] for r in frequency],
                                             "Top Circulated Books", "circulation_frequency",
                                             "Book", "Times borrowed")
            if path:
                paths.append(path)
        low = self.get_low_stock_books()
        if low:
            path = chart_generator.bar_chart([str(r["BookName"])[:18] for r in low],
                                             [r["NumStorage"] for r in low],
                                             f"Low Stock (< {LOW_STOCK_THRESHOLD})", "low_stock",
                                             "Book", "Stock quantity")
            if path:
                paths.append(path)
        log_operation("CHARTS", None, f"Generated {len(paths)} chart(s)")
        return paths


stats_service = StatsService()
