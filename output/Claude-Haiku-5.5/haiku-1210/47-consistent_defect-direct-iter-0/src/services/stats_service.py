"""System statistics and chart data preparation."""
import datetime

from config.settings import LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatsService:
    """Aggregated statistics derived from database queries."""

    @staticmethod
    def _scalar(sql, params=()):
        rows = db_manager.execute_query(sql, params)
        if not rows:
            return 0
        value = rows[0].get("c")
        return int(value or 0)

    def get_summary(self):
        cutoff = (datetime.date.today() - datetime.timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS c FROM book"),
            "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
            "current_loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "reservations": self._scalar(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 0 AND BookingState > 0"),
            "overdue_loans": self._scalar(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1 AND BorrowTime < ?",
                (cutoff,)),
            "low_stock_books": len(self.get_low_stock_books()),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage, NumCanBorrow FROM book "
            "WHERE NumStorage < ? ORDER BY NumStorage, BookName", (threshold,))

    def get_circulation_frequency(self):
        """Books sorted by how many times they have been borrowed (descending)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ur.RecordId) AS Times FROM book b "
            "LEFT JOIN user_book ur ON ur.BookId = b.BookId "
            "AND (ur.BorrowState = 1 OR ur.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName")

    def get_category_distribution(self):
        return db_manager.execute_query(
            "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS CategoryName, "
            "COUNT(*) AS Total FROM book GROUP BY CategoryName ORDER BY Total DESC")

    def get_copy_status(self):
        rows = db_manager.execute_query(
            "SELECT COALESCE(SUM(NumCanBorrow), 0) AS Available, "
            "COALESCE(SUM(NumStorage), 0) AS Total FROM book")
        if not rows:
            return {"available": 0, "on_loan": 0}
        available = int(rows[0]["Available"] or 0)
        total = int(rows[0]["Total"] or 0)
        return {"available": available, "on_loan": max(total - available, 0)}

    def generate_charts(self):
        """Generate PNG charts from database results. Returns a list of saved file paths."""
        paths = []
        frequency = self.get_circulation_frequency()[:10]
        if frequency:
            path = chart_generator.bar_chart(
                [(r["BookName"], r["Times"]) for r in frequency],
                "Top Books by Circulation Frequency", "circulation_frequency",
                xlabel="Book", ylabel="Times borrowed")
            if path:
                paths.append(path)
        categories = self.get_category_distribution()
        if categories:
            path = chart_generator.pie_chart(
                [(r["CategoryName"], r["Total"]) for r in categories],
                "Book Titles by Category", "category_distribution")
            if path:
                paths.append(path)
        status = self.get_copy_status()
        path = chart_generator.pie_chart(
            [("Available", status["available"]), ("On loan", status["on_loan"])],
            "Copy Availability", "copy_status")
        if path:
            paths.append(path)
        return paths


stats_service = StatsService()
