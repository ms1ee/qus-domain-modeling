"""System-wide statistics and chart data service."""
from config import settings
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatsService:
    """Provides aggregate statistics and generates statistical charts."""

    def _scalar(self, sql, params=()):
        rows = db_manager.execute_query(sql, params)
        return rows[0]["c"] if rows else 0

    def get_summary(self):
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS c FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
            "active_loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "active_reservations": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
        }

    def get_low_stock_books(self, threshold=settings.LOW_STOCK_THRESHOLD):
        return db_manager.execute_query(
            "SELECT BookName AS book_name, BookId AS book_id, NumStorage AS num_storage "
            "FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (threshold,))

    def get_circulation_frequency(self):
        return db_manager.execute_query(
            "SELECT b.BookId AS book_id, b.BookName AS book_name, COUNT(ub.RecordId) AS times "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName")

    def get_category_distribution(self):
        return db_manager.execute_query(
            "SELECT COALESCE(Category, 'Uncategorized') AS category, COUNT(*) AS total "
            "FROM book GROUP BY category ORDER BY total DESC")

    def generate_charts(self):
        """Generate bar and pie charts from database results. Returns list of PNG paths."""
        chart_generator.cleanup_old_charts()
        paths = []
        frequency = self.get_circulation_frequency()[:10]
        path = chart_generator.bar_chart(
            [r["book_name"] for r in frequency], [r["times"] for r in frequency],
            "Top 10 Most Circulated Books", "circulation_frequency")
        if path:
            paths.append(path)
        distribution = self.get_category_distribution()
        path = chart_generator.pie_chart(
            [r["category"] for r in distribution], [r["total"] for r in distribution],
            "Book Distribution by Category", "category_distribution")
        if path:
            paths.append(path)
        low_stock = self.get_low_stock_books()
        path = chart_generator.bar_chart(
            [r["book_name"] for r in low_stock], [r["num_storage"] for r in low_stock],
            f"Low Stock Books (fewer than {settings.LOW_STOCK_THRESHOLD} copies)", "low_stock")
        if path:
            paths.append(path)
        return paths


stats_service = StatsService()
