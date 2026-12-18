"""System-wide statistics queries for administrators."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.database import db_manager


def _scalar(sql):
    rows = db_manager.execute_query(sql)
    return rows[0]["c"] if rows else 0


class StatsService:
    """Aggregated statistics for the administrator dashboard."""

    def get_overview(self):
        return {
            "total_books": _scalar("SELECT COUNT(*) AS c FROM book"),
            "total_users": _scalar("SELECT COUNT(*) AS c FROM user"),
            "current_loans": _scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "current_reservations": _scalar(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 0 AND BookingState > 0"
            ),
            "total_copies": _scalar("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
            "available_copies": _scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS c FROM book"),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose stock quantity is below the threshold."""
        return db_manager.execute_query(
            "SELECT BookName, BookId, NumStorage, NumCanBorrow FROM book "
            "WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (int(threshold),),
        )

    def get_circulation_frequency(self):
        """Books sorted by how often they have been borrowed (most first)."""
        return db_manager.execute_query(
            "SELECT b.BookId AS BookId, b.BookName AS BookName, COUNT(u.RecordId) AS times_borrowed "
            "FROM book b LEFT JOIN user_book u ON u.BookId = b.BookId AND u.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY times_borrowed DESC, b.BookName"
        )


stats_service = StatsService()
