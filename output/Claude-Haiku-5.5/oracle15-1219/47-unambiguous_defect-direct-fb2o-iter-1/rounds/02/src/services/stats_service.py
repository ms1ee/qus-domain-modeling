"""System-wide statistics and chart data."""
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS
from services.book_service import book_service
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager
from utils.logger import log_error


class StatsService:
    @staticmethod
    def _scalar(sql, params=()):
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseError:
            return 0
        return int(rows[0]["c"]) if rows else 0

    def get_summary(self):
        cutoff = (date.today() - timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS c FROM book"),
            "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
            "active_loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "overdue_loans": self._scalar(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1 AND BorrowTime < ?", (cutoff,)),
            "active_reservations": self._scalar(
                "SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
            "low_stock_books": len(book_service.get_low_stock_books()),
        }

    def get_low_stock_books(self):
        return book_service.get_low_stock_books()

    def get_circulation_frequency(self):
        """Books sorted by how many times they have been borrowed (most first)."""
        try:
            return db_manager.execute_query(
                "SELECT b.BookId, b.BookName, COUNT(ub.StudentId) AS times FROM book b "
                "LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
                "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName ASC")
        except DatabaseError:
            return []

    def get_category_distribution(self):
        try:
            return db_manager.execute_query(
                "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS category, COUNT(*) AS c "
                "FROM book GROUP BY category ORDER BY c DESC")
        except DatabaseError:
            return []

    def generate_charts(self):
        """Create a circulation bar chart and a category pie chart. Returns saved PNG paths."""
        paths = []
        try:
            frequency = self.get_circulation_frequency()[:10]
            frequency = [row for row in frequency if row["times"] > 0]
            if frequency:
                path = chart_generator.generate_bar_chart(
                    [row["BookName"] for row in frequency],
                    [row["times"] for row in frequency],
                    "Top Circulated Books", "circulation_bar")
                if path:
                    paths.append(path)
            categories = self.get_category_distribution()
            if categories:
                path = chart_generator.generate_pie_chart(
                    [row["category"] for row in categories],
                    [row["c"] for row in categories],
                    "Book Distribution by Category", "category_pie")
                if path:
                    paths.append(path)
        except Exception as exc:
            log_error("generate_charts", str(exc))
        return paths


stats_service = StatsService()
