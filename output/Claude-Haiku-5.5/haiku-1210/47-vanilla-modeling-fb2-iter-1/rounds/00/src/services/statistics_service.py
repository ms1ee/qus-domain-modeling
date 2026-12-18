"""System-wide statistics for administrators."""

from config import settings
from utils.database import db_manager


class StatisticsService:
    """Aggregates counts, low-stock books, and circulation frequency."""

    def __init__(self, db=None):
        self.db = db or db_manager

    def _count(self, sql, params=()) -> int:
        rows = self.db.execute_query(sql, params)
        return int(rows[0]["c"] or 0) if rows else 0

    def get_overview(self) -> dict:
        low_rows = self.db.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, BookId",
            (settings.LOW_STOCK_THRESHOLD,),
        )
        frequency_rows = self.db.execute_query(
            "SELECT b.BookId AS book_id, b.BookName AS book_name, COUNT(ub.StudentId) AS times "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookId"
        )
        category_rows = self.db.execute_query(
            "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS category, COUNT(*) AS count "
            "FROM book GROUP BY category ORDER BY count DESC"
        )
        overdue_cutoff = f"-{settings.LOAN_PERIOD_DAYS} days"
        return {
            "total_books": self._count("SELECT COUNT(*) AS c FROM book"),
            "total_users": self._count("SELECT COUNT(*) AS c FROM user"),
            "active_loans": self._count("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "overdue_loans": self._count(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1 AND BorrowTime < date('now', ?)",
                (overdue_cutoff,),
            ),
            "reservations": self._count(
                "SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0 AND BorrowState = 0"
            ),
            "low_stock": [
                {"book_id": row["BookId"], "book_name": row["BookName"], "num_storage": int(row["NumStorage"] or 0)}
                for row in low_rows
            ],
            "circulation_frequency": [
                {"book_id": row["book_id"], "book_name": row["book_name"], "times": int(row["times"] or 0)}
                for row in frequency_rows
            ],
            "category_counts": [
                {"category": row["category"], "count": int(row["count"] or 0)} for row in category_rows
            ],
        }


statistics_service = StatisticsService()
