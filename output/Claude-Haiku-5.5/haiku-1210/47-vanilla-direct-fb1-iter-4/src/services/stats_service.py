"""System-wide statistics for administrators."""
from config import settings
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatsService:
    def _scalar(self, sql):
        rows = db_manager.execute_query(sql)
        if rows and rows[0]["c"] is not None:
            return rows[0]["c"]
        return 0

    def get_summary(self):
        total_copies = self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book")
        available = self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS c FROM book")
        low_rows = db_manager.execute_query(
            "SELECT BookName, BookId, NumCanBorrow FROM book WHERE NumCanBorrow < ? "
            "ORDER BY NumCanBorrow, BookName", (settings.LOW_STOCK_THRESHOLD,))
        ranking_rows = db_manager.execute_query(
            "SELECT b.BookName, b.BookId, COUNT(ub.BookId) AS Frequency FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName")
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS c FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
            "active_loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "active_reservations": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
            "total_copies": total_copies,
            "available_copies": available,
            "on_loan_copies": max(0, total_copies - available),
            "low_stock": [
                {"title": row["BookName"], "book_id": row["BookId"], "stock": row["NumCanBorrow"]}
                for row in low_rows
            ],
            "circulation_ranking": [
                {"title": row["BookName"], "book_id": row["BookId"], "count": row["Frequency"]}
                for row in ranking_rows
            ],
        }

    def generate_charts(self, summary=None):
        """Generate statistical charts and return the saved PNG paths."""
        if summary is None:
            summary = self.get_summary()
        return chart_generator.generate_statistics_charts(summary)


stats_service = StatsService()
