"""System-wide statistics for administrators."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.database import DatabaseError, db_manager
from utils.logger import log_error


class StatsService:
    def _scalar(self, sql):
        rows = db_manager.execute_query(sql)
        return int(rows[0]["c"] or 0) if rows else 0

    def get_summary(self):
        """Totals of books, users, loans and reservations, or None on error."""
        try:
            return {
                "total_books": self._scalar("SELECT COUNT(*) AS c FROM book"),
                "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
                "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
                "active_loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
                "active_reservations": self._scalar(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
            }
        except DatabaseError as exc:
            log_error("summary", str(exc))
            return None

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose stock quantity is below the threshold."""
        try:
            return db_manager.execute_query(
                "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? "
                "ORDER BY NumStorage, BookName", (threshold,))
        except DatabaseError as exc:
            log_error("low_stock", str(exc))
            return None

    def get_circulation_frequency(self):
        """Books sorted by circulation frequency (descending)."""
        try:
            return db_manager.execute_query(
                "SELECT b.BookId, b.BookName, COUNT(u.StudentId) AS frequency FROM book b "
                "LEFT JOIN user_book u ON u.BookId = b.BookId "
                "GROUP BY b.BookId, b.BookName ORDER BY frequency DESC, b.BookName")
        except DatabaseError as exc:
            log_error("frequency", str(exc))
            return None


stats_service = StatsService()
