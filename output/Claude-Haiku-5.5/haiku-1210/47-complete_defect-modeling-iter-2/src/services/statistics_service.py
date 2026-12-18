"""System-wide statistics for administrators."""
from config import settings
from utils.database import db_manager, DatabaseError
from utils.logger import log_error


class StatisticsService:
    """Aggregated figures used by the statistics screen and charts."""

    def __init__(self, db=None):
        self._db = db or db_manager

    def _scalar(self, sql, params=()) -> int:
        rows = self._db.execute_query(sql, params)
        return int(rows[0]["c"]) if rows else 0

    def get_summary(self):
        """Return a dictionary of statistics, or None on database errors."""
        try:
            return {
                "total_books": self._scalar("SELECT COUNT(*) AS c FROM book"),
                "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
                "active_loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
                "reservations": self._scalar(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 0 AND BookingState > 0"
                ),
                "low_stock": self._db.execute_query(
                    "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
                    "ORDER BY NumStorage, BookName",
                    (settings.LOW_STOCK_THRESHOLD,),
                ),
                "frequency": self._db.execute_query(
                    "SELECT b.BookId AS BookId, b.BookName AS BookName, COUNT(u.rowid) AS times "
                    "FROM book b LEFT JOIN user_book u ON u.BookId = b.BookId AND u.BookingState = 0 "
                    "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName"
                ),
            }
        except DatabaseError as exc:
            log_error("statistics", str(exc))
            return None


statistics_service = StatisticsService()
