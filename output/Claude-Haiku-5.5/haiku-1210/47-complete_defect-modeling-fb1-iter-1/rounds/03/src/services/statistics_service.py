"""System-wide statistics and chart data preparation."""
from config.settings import LOW_STOCK_THRESHOLD
from services.borrow_service import borrow_service
from utils.chart_generator import chart_generator
from utils.database import db_manager


def _short(text, length=18):
    text = str(text or "")
    return text if len(text) <= length else text[:length] + "..."


class StatisticsService:
    def _count(self, sql, params=()):
        rows = db_manager.execute_query(sql, params)
        return int(rows[0]["cnt"] or 0) if rows else 0

    def get_summary(self):
        return {
            "total_books": self._count("SELECT COUNT(*) AS cnt FROM book"),
            "total_copies": self._count("SELECT COALESCE(SUM(NumStorage), 0) AS cnt FROM book"),
            "total_users": self._count("SELECT COUNT(*) AS cnt FROM user"),
            "active_loans": self._count("SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1"),
            "overdue_loans": len(borrow_service.get_overdue_loans()),
            "active_reservations": self._count(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 0 AND BookingState > 0"),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose stock quantity is below the threshold."""
        return db_manager.execute_query(
            "SELECT BookName, BookId, NumStorage, NumCanBorrow FROM book "
            "WHERE NumStorage < ? ORDER BY NumStorage, BookName", (threshold,))

    def get_circulation_frequency(self, limit=None):
        """Books sorted by how many times they have been circulated (most first)."""
        sql = ("SELECT b.BookName AS BookName, b.BookId AS BookId, COUNT(ur.RecordId) AS Times "
               "FROM book b LEFT JOIN user_book ur ON ur.BookId = b.BookId "
               "AND (ur.BorrowState = 1 OR ur.ReturnTime IS NOT NULL) "
               "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName")
        rows = db_manager.execute_query(sql)
        return rows[:limit] if limit else rows

    def get_category_distribution(self):
        return db_manager.execute_query(
            "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS Category, "
            "COALESCE(SUM(NumStorage), 0) AS Total FROM book GROUP BY 1 ORDER BY Total DESC")

    def generate_charts(self):
        """Create bar and pie charts from database results; returns saved PNG paths."""
        paths = []
        frequency = self.get_circulation_frequency(limit=10)
        if frequency:
            paths.append(chart_generator.bar_chart(
                title="Top circulated books",
                labels=[_short(row["BookName"]) for row in frequency],
                values=[row["Times"] for row in frequency],
                prefix="circulation_bar",
                xlabel="Book",
                ylabel="Times circulated"))
        categories = [row for row in self.get_category_distribution() if row["Total"] > 0]
        if categories:
            paths.append(chart_generator.pie_chart(
                title="Collection by category",
                labels=[row["Category"] for row in categories],
                values=[row["Total"] for row in categories],
                prefix="category_pie"))
        return [path for path in paths if path]


statistics_service = StatisticsService()
