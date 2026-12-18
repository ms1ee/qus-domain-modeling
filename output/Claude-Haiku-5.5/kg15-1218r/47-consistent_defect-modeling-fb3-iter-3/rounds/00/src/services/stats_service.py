"""System-wide statistics and chart generation."""

from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from utils.database import DatabaseError, db_manager


class StatsService:
    def _scalar(self, sql, params=()):
        try:
            return int(db_manager.execute_query(sql, params)[0]["c"])
        except (DatabaseError, IndexError, KeyError, TypeError, ValueError):
            return 0

    def get_summary(self):
        """Overall counts used by the statistics screens."""
        cutoff = (date.today() - timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        summary = {
            "total_books": self._scalar("SELECT COUNT(*) AS c FROM book"),
            "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
            "active_loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "reservations": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
            "overdue_loans": self._scalar(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1 AND BorrowTime < ?", (cutoff,)),
        }
        summary["low_stock_count"] = len(self.get_low_stock_books())
        return summary

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose stock quantity is below the threshold."""
        try:
            rows = db_manager.execute_query(
                "SELECT BookId, BookName, NumStorage, NumCanBorrow FROM book "
                "WHERE NumStorage < ? ORDER BY NumStorage, BookName",
                (threshold,),
            )
        except DatabaseError:
            return []
        return [
            {
                "book_id": row["BookId"],
                "title": row["BookName"],
                "stock": int(row["NumStorage"]),
                "available": int(row["NumCanBorrow"]),
            }
            for row in rows
        ]

    def get_circulation_frequency(self):
        """All books with their borrow counts, sorted by frequency (descending)."""
        try:
            rows = db_manager.execute_query(
                "SELECT b.BookId AS book_id, b.BookName AS title, "
                "(SELECT COUNT(*) FROM user_book r WHERE r.BookId = b.BookId) AS times "
                "FROM book b ORDER BY times DESC, b.BookName"
            )
        except DatabaseError:
            return []
        return [{"book_id": r["book_id"], "title": r["title"], "times": int(r["times"])} for r in rows]

    def generate_charts(self):
        """Generate the statistical charts and return the saved PNG paths."""
        from utils.chart_generator import chart_generator  # lazy: matplotlib is heavy

        return chart_generator.generate_all()

    def clear_old_charts(self):
        from utils.chart_generator import chart_generator

        return chart_generator.clear_old_charts()


stats_service = StatsService()
