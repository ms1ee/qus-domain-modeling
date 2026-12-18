"""System-wide statistics and chart generation."""
from config.settings import BUSINESS_RULES
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatsService:
    """Aggregates counts for administrators."""

    def _scalar(self, sql, params=()):
        rows = db_manager.execute_query(sql, params)
        return int(rows[0]["n"] or 0) if rows else 0

    def get_overview(self):
        return {
            "books": self._scalar("SELECT COUNT(*) AS n FROM book"),
            "users": self._scalar("SELECT COUNT(*) AS n FROM user"),
            "loans": self._scalar("SELECT COUNT(*) AS n FROM user_book WHERE BorrowState = 1"),
            "reservations": self._scalar(
                "SELECT COUNT(*) AS n FROM user_book WHERE BookingState > 0"),
        }

    def get_low_stock_books(self):
        threshold = BUSINESS_RULES["low_stock_threshold"]
        return db_manager.execute_query(
            "SELECT BookName AS title, BookId AS book_id, NumStorage AS stock FROM book "
            "WHERE NumStorage < ? ORDER BY NumStorage, BookId", (threshold,))

    def get_circulation_frequency(self):
        return db_manager.execute_query(
            "SELECT b.BookId AS book_id, b.BookName AS title, COUNT(ub.BookId) AS times "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookId ASC")

    def get_category_distribution(self):
        return db_manager.execute_query(
            "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS category, "
            "COUNT(*) AS n FROM book GROUP BY category ORDER BY n DESC")

    def generate_charts(self):
        """Create a circulation bar chart and a category pie chart. Returns saved paths."""
        paths = []
        frequency = [r for r in self.get_circulation_frequency() if r["times"]][:10]
        if frequency:
            path = chart_generator.generate_bar_chart(
                [r["book_id"] for r in frequency], [r["times"] for r in frequency],
                "Top circulated books", name="circulation_bar",
                x_label="Book ID", y_label="Times in circulation")
            if path:
                paths.append(path)
        categories = self.get_category_distribution()
        if categories:
            path = chart_generator.generate_pie_chart(
                [r["category"] for r in categories], [r["n"] for r in categories],
                "Book distribution by category", name="category_pie")
            if path:
                paths.append(path)
        return paths


stats_service = StatsService()
