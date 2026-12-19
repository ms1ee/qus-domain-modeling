"""System-wide statistics for administrators."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.database import DatabaseError, db_manager


class StatsService:
    def _scalar(self, sql, params=()):
        rows = db_manager.execute_query(sql, params)
        return rows[0]["total"] if rows else 0

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose stock quantity is below the threshold."""
        return db_manager.execute_query(
            "SELECT BookId AS book_id, BookName AS book_name, NumStorage AS stock "
            "FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (threshold,),
        )

    def get_circulation_frequency(self):
        """Books sorted by how often they have been borrowed (most frequent first)."""
        return db_manager.execute_query(
            "SELECT b.BookId AS book_id, b.BookName AS book_name, COUNT(ub.id) AS times "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName"
        )

    def get_summary(self):
        """Return the summary dictionary, or None if the database is unavailable."""
        try:
            return {
                "total_books": self._scalar("SELECT COUNT(*) AS total FROM book"),
                "total_users": self._scalar("SELECT COUNT(*) AS total FROM user"),
                "active_loans": self._scalar("SELECT COUNT(*) AS total FROM user_book WHERE BorrowState = 1"),
                "active_reservations": self._scalar(
                    "SELECT COUNT(*) AS total FROM user_book WHERE BookingState > 0"),
                "low_stock": self.get_low_stock_books(),
                "frequency": self.get_circulation_frequency(),
            }
        except DatabaseError:
            return None


stats_service = StatsService()
