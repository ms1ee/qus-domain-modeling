"""System-wide statistics for administrators."""
from config import settings
from utils.database import db_manager
from utils.errors import DatabaseError
from utils.logger import log_error


class StatsService:
    def get_summary(self):
        """Return totals of books, copies, users, loans and reservations, or None on error."""
        try:
            def count(sql):
                return db_manager.execute_query(sql)[0]["c"]

            return {
                "total_books": count("SELECT COUNT(*) AS c FROM book"),
                "total_copies": count("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
                "total_users": count("SELECT COUNT(*) AS c FROM user"),
                "active_loans": count("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
                "active_reservations": count(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 0 AND BookingState > 0"),
            }
        except DatabaseError as exc:
            log_error("STATS", str(exc))
            return None

    def get_low_stock_books(self, threshold=None):
        """Books whose stock quantity is below the threshold (title and stock)."""
        limit = settings.LOW_STOCK_THRESHOLD if threshold is None else threshold
        try:
            return db_manager.execute_query(
                "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? "
                "ORDER BY NumStorage, BookName", (limit,))
        except DatabaseError:
            return []

    def get_circulation_frequency(self):
        """Every book with its number of circulation records, most circulated first."""
        try:
            return db_manager.execute_query(
                "SELECT b.BookId, b.BookName, COUNT(u.RecordId) AS times FROM book b "
                "LEFT JOIN user_book u ON u.BookId = b.BookId "
                "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName")
        except DatabaseError:
            return []


stats_service = StatsService()
