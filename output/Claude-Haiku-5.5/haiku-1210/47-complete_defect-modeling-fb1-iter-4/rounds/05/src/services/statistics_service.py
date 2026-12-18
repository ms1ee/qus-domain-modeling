"""System-wide statistics and chart data preparation."""
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatisticsService:
    def _scalar(self, sql, params=()):
        rows = db_manager.execute_query(sql, params)
        return int(rows[0]["c"] or 0) if rows else 0

    def get_summary(self):
        cutoff = (date.today() - timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS c FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
            "active_loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "active_reservations": self._scalar(
                "SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
            "overdue_loans": self._scalar(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1 AND BorrowTime < ?",
                (cutoff,)),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose stock quantity is below the threshold: title and current stock."""
        return db_manager.execute_query(
            "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, BookName", (threshold,))

    def get_circulation_frequency(self):
        """Books sorted by how many times they have been circulated (highest first)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.RecordId) AS Times FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName")

    def get_category_circulation(self):
        return db_manager.execute_query(
            "SELECT COALESCE(NULLIF(TRIM(b.Category), ''), 'Uncategorized') AS Category, "
            "COUNT(ub.RecordId) AS Times FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
            "GROUP BY 1 ORDER BY Times DESC")

    def generate_charts(self):
        """Generate bar and pie charts into data/charts. Returns list of saved PNG paths."""
        paths = []
        frequency = [row for row in self.get_circulation_frequency() if row["Times"] > 0][:10]
        if frequency:
            path = chart_generator.bar_chart(
                "Top circulated books",
                [row["BookName"] for row in frequency],
                [row["Times"] for row in frequency],
                prefix="circulation_bar")
            if path:
                paths.append(path)
        categories = [row for row in self.get_category_circulation() if row["Times"] > 0]
        if categories:
            path = chart_generator.pie_chart(
                "Circulation share by category",
                [row["Category"] for row in categories],
                [row["Times"] for row in categories],
                prefix="category_pie")
            if path:
                paths.append(path)
        return paths


statistics_service = StatisticsService()
