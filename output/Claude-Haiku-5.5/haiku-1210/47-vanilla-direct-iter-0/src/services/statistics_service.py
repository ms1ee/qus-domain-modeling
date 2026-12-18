"""System-wide statistics for administrators."""

from config.settings import LOW_STOCK_THRESHOLD
from utils.database import db_manager


def _scalar(sql: str) -> int:
    rows = db_manager.execute_query(sql)
    if not rows:
        return 0
    return int(rows[0]["value"] or 0)


class StatisticsService:
    """Aggregated statistics computed from database query results."""

    def get_overview(self) -> dict:
        return {
            "books": _scalar("SELECT COUNT(*) AS value FROM book"),
            "copies": _scalar("SELECT COALESCE(SUM(NumStorage), 0) AS value FROM book"),
            "users": _scalar("SELECT COUNT(*) AS value FROM user"),
            "active_loans": _scalar("SELECT COUNT(*) AS value FROM user_book WHERE BorrowState = 1"),
            "reservations": _scalar("SELECT COUNT(*) AS value FROM user_book WHERE BookingState > 0"),
        }

    def get_low_stock_books(self, threshold: int = LOW_STOCK_THRESHOLD) -> list:
        """Books whose stock quantity is below the threshold (default 3)."""
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (threshold,),
        )

    def get_circulation_frequency(self) -> list:
        """Number of borrow events per book, sorted by frequency (highest first)."""
        return db_manager.execute_query(
            """SELECT b.BookId, b.BookName, COUNT(h.Id) AS Frequency
               FROM book b
               LEFT JOIN borrow_history h ON b.BookId = h.BookId AND h.Action = 'BORROW'
               GROUP BY b.BookId, b.BookName
               ORDER BY Frequency DESC, b.BookName"""
        )


statistics_service = StatisticsService()
