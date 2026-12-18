"""System-wide statistics queries."""

from config.settings import LOW_STOCK_THRESHOLD
from utils.database import db_manager


class StatsService:
    @staticmethod
    def _scalar(sql, params=()):
        rows = db_manager.execute_query(sql, params)
        if not rows:
            return 0
        return int(next(iter(rows[0].values())) or 0)

    def get_overview(self):
        return {
            "total_books": self._scalar("SELECT COUNT(*) FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) FROM user"),
            "copies_on_shelf": self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) FROM book"),
            "active_loans": self._scalar("SELECT COUNT(*) FROM user_book WHERE BorrowState = 1"),
            "active_reservations": self._scalar("SELECT COUNT(*) FROM user_book WHERE BookingState > 0"),
            "low_stock_count": len(self.get_low_stock_books()),
        }

    def get_low_stock_books(self):
        """Books whose stock quantity is below the low-stock threshold."""
        return db_manager.execute_query(
            "SELECT BookName AS title, BookId AS book_id, NumStorage AS stock FROM book "
            "WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (LOW_STOCK_THRESHOLD,),
        )

    def get_circulation_frequency(self):
        """All books with their borrow counts, sorted by frequency (descending)."""
        return db_manager.execute_query(
            "SELECT b.BookId AS book_id, b.BookName AS title, COUNT(l.LogId) AS count "
            "FROM book b LEFT JOIN circulation_log l ON l.BookId = b.BookId AND l.Action = 'BORROW' "
            "GROUP BY b.BookId, b.BookName ORDER BY count DESC, b.BookName"
        )

    def get_category_distribution(self):
        return db_manager.execute_query(
            "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS category, "
            "COUNT(*) AS count FROM book GROUP BY category ORDER BY count DESC"
        )

    def get_loan_status(self):
        return {
            "on_loan": self._scalar("SELECT COUNT(*) FROM user_book WHERE BorrowState = 1"),
            "on_shelf": self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) FROM book"),
        }


stats_service = StatsService()
