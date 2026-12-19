"""System-wide statistics and chart data."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatsService:
    """Aggregates database data for the administrator statistics views."""

    def _scalar(self, sql, params=()):
        rows = db_manager.execute_query(sql, params)
        if not rows:
            return 0
        value = list(rows[0].values())[0]
        return int(value or 0)

    def get_overview(self):
        return {
            "total_books": self._scalar("SELECT COUNT(*) FROM book"),
            "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) FROM user"),
            "active_loans": self._scalar("SELECT COUNT(*) FROM user_book WHERE BorrowState = 1"),
            "pending_reservations": self._scalar(
                "SELECT COUNT(*) FROM user_book WHERE BorrowState = 0 AND BookingState > 0"
            ),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return db_manager.execute_query(
            "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, BookName",
            (threshold,),
        )

    def get_circulation_frequency(self):
        """Books sorted by how many times they have been loaned (most first)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(u.RecordId) AS times FROM book b "
            "LEFT JOIN user_book u ON u.BookId = b.BookId AND u.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName ASC"
        )

    def get_category_distribution(self):
        return db_manager.execute_query(
            "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS category, COUNT(*) AS c "
            "FROM book GROUP BY category ORDER BY c DESC"
        )

    def generate_charts(self):
        """Create a bar chart (circulation) and a pie chart (categories). Returns PNG paths."""
        paths = []
        frequency = self.get_circulation_frequency()[:10]
        if frequency:
            path = chart_generator.bar_chart(
                [str(row["BookName"])[:20] for row in frequency],
                [int(row["times"]) for row in frequency],
                "Top circulated books",
                "circulation_bar",
                "Book",
                "Number of loans",
            )
            if path:
                paths.append(path)
        categories = self.get_category_distribution()
        if categories:
            path = chart_generator.pie_chart(
                [str(row["category"]) for row in categories],
                [int(row["c"]) for row in categories],
                "Book distribution by category",
                "category_pie",
            )
            if path:
                paths.append(path)
        return paths


stats_service = StatsService()
