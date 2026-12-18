"""System-wide statistics and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation


class StatsService:
    """Aggregates database statistics for administrators."""

    def _scalar(self, sql, params=()):
        rows = db_manager.execute_query(sql, params)
        return rows[0]["c"] if rows else 0

    def get_summary(self):
        try:
            return {
                "total_books": self._scalar("SELECT COUNT(*) AS c FROM book"),
                "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
                "available_copies": self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS c FROM book"),
                "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
                "active_loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
                "reservations": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
            }
        except DatabaseError:
            return None

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD) -> list:
        try:
            return db_manager.execute_query(
                "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? "
                "ORDER BY NumStorage, BookName",
                (threshold,),
            )
        except DatabaseError:
            return []

    def get_circulation_frequency(self) -> list:
        try:
            return db_manager.execute_query(
                "SELECT b.BookId, b.BookName, COUNT(ub.StudentId) AS Frequency "
                "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
                "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName ASC"
            )
        except DatabaseError:
            return []

    def generate_charts(self) -> list:
        paths = []
        frequency = self.get_circulation_frequency()[:10]
        if frequency:
            path = chart_generator.generate_bar_chart(
                [row["BookName"] for row in frequency],
                [row["Frequency"] for row in frequency],
                "Top 10 Books by Circulation Frequency",
                "circulation_bar",
            )
            if path:
                paths.append(path)
        try:
            categories = db_manager.execute_query(
                "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS Cat, COUNT(*) AS Total "
                "FROM book GROUP BY Cat ORDER BY Total DESC"
            )
        except DatabaseError:
            categories = []
        if categories:
            path = chart_generator.generate_pie_chart(
                [row["Cat"] for row in categories],
                [row["Total"] for row in categories],
                "Book Titles by Category",
                "category_pie",
            )
            if path:
                paths.append(path)
        log_operation("CHART_GENERATE", "SYSTEM", f"{len(paths)} chart(s) generated")
        return paths


stats_service = StatsService()
