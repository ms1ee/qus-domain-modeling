"""System-wide statistics and chart data."""

from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatsService:
    """Aggregates counts, low-stock lists and circulation frequency from the database."""

    @staticmethod
    def _scalar(sql, params=()):
        rows = db_manager.execute_query(sql, params)
        return int(rows[0]["total"] or 0) if rows else 0

    def get_summary(self):
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS total FROM book"),
            "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS total FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS total FROM user"),
            "active_loans": self._scalar("SELECT COUNT(*) AS total FROM user_book WHERE BorrowState = 1"),
            "reservations": self._scalar(
                "SELECT COUNT(*) AS total FROM user_book WHERE BorrowState = 0 "
                "AND BookingState > 0 AND ReturnTime IS NULL"
            ),
            "low_stock": db_manager.execute_query(
                "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
                (LOW_STOCK_THRESHOLD,),
            ),
        }

    def get_circulation_frequency(self, limit=None):
        """Books sorted by how many times they have been circulated (highest first)."""
        rows = db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(u.Id) AS Times FROM book b "
            "LEFT JOIN user_book u ON u.BookId = b.BookId AND (u.BorrowState = 1 OR u.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName"
        )
        return rows[:limit] if limit else rows

    def generate_charts(self):
        """Create PNG charts from database results. Returns a list of saved file paths."""
        saved = []
        top = self.get_circulation_frequency(limit=10)
        bar = chart_generator.bar_chart(
            "Top 10 Books by Circulation Frequency",
            [row["BookName"][:20] for row in top],
            [row["Times"] for row in top],
            "circulation_frequency",
            ylabel="Times circulated",
        )
        if bar:
            saved.append(bar)
        categories = db_manager.execute_query(
            "SELECT COALESCE(Category, 'Uncategorized') AS Category, SUM(NumStorage) AS Total "
            "FROM book GROUP BY COALESCE(Category, 'Uncategorized') ORDER BY Category"
        )
        pie = chart_generator.pie_chart(
            "Stock Distribution by Category",
            [row["Category"] for row in categories],
            [row["Total"] or 0 for row in categories],
            "stock_by_category",
        )
        if pie:
            saved.append(pie)
        status = db_manager.execute_query(
            "SELECT COALESCE(SUM(NumCanBorrow), 0) AS Available, "
            "COALESCE(SUM(NumStorage - NumCanBorrow), 0) AS OnLoan FROM book"
        )[0]
        status_pie = chart_generator.pie_chart(
            "Copies Available vs On Loan",
            ["Available", "On loan"],
            [status["Available"], status["OnLoan"]],
            "availability_status",
        )
        if status_pie:
            saved.append(status_pie)
        return saved


stats_service = StatsService()
