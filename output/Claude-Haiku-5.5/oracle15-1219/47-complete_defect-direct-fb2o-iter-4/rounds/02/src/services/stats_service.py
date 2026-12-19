"""System statistics service and chart data preparation."""
from config.settings import LOW_STOCK_THRESHOLD
from services.book_service import book_service
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager


class StatsService:
    @staticmethod
    def _count(sql, params=()):
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseError:
            return 0
        return int(rows[0]["value"] or 0) if rows else 0

    def get_overview(self):
        return {
            "total_books": self._count("SELECT COUNT(*) AS value FROM book"),
            "total_copies": self._count("SELECT COALESCE(SUM(NumStorage), 0) AS value FROM book"),
            "total_users": self._count("SELECT COUNT(*) AS value FROM user"),
            "active_loans": self._count("SELECT COUNT(*) AS value FROM user_book WHERE BorrowState = 1"),
            "reservations": self._count(
                "SELECT COUNT(*) AS value FROM user_book WHERE BookingState > 0 AND BorrowState = 0"
            ),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return book_service.get_low_stock_books(threshold)

    def get_circulation_frequency(self, limit=None):
        """Books sorted by number of loans (most circulated first)."""
        sql = ("SELECT b.BookId, b.BookName, COUNT(CASE WHEN ub.BookingState = 0 THEN 1 END) AS times "
               "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
               "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName")
        params = ()
        if limit:
            sql += " LIMIT ?"
            params = (int(limit),)
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def get_category_distribution(self):
        try:
            return db_manager.execute_query(
                "SELECT COALESCE(Category, 'Uncategorized') AS category, SUM(NumStorage) AS total "
                "FROM book GROUP BY COALESCE(Category, 'Uncategorized') ORDER BY total DESC"
            )
        except DatabaseError:
            return []

    def generate_charts(self):
        """Create a bar chart (circulation frequency) and a pie chart (category distribution)."""
        paths = []
        frequency = self.get_circulation_frequency(limit=10)
        if frequency:
            paths.append(chart_generator.generate_bar_chart(
                [str(row["BookName"])[:20] for row in frequency],
                [int(row["times"]) for row in frequency],
                "Top 10 Most Circulated Books",
                "circulation_frequency",
            ))
        distribution = self.get_category_distribution()
        if distribution:
            paths.append(chart_generator.generate_pie_chart(
                [str(row["category"]) for row in distribution],
                [int(row["total"] or 0) for row in distribution],
                "Book Collection by Category",
                "category_distribution",
            ))
        return [path for path in paths if path]


stats_service = StatsService()
