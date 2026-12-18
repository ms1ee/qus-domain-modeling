"""Read-only statistics queries used by the administrator reports and charts."""
from config.settings import LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from utils.database import db_manager


class StatsService:
    """Aggregated figures for system statistics."""

    @staticmethod
    def _count(sql, params=()):
        rows = db_manager.execute_query(sql, params)
        return int(rows[0]["cnt"] or 0) if rows else 0

    def get_overdue_count(self):
        return self._count("SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1 "
                           "AND BorrowTime < date('now', ?)", (f"-{LOAN_PERIOD_DAYS} days",))

    def get_totals(self):
        return {
            "books": self._count("SELECT COUNT(*) AS cnt FROM book"),
            "users": self._count("SELECT COUNT(*) AS cnt FROM user"),
            "loans": self._count("SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1"),
            "reservations": self._count("SELECT COUNT(*) AS cnt FROM user_book WHERE BookingState > 0"),
            "overdue": self.get_overdue_count(),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (threshold,))

    def get_circulation_frequency(self):
        """Books sorted by how many times they have been circulated (highest first)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, "
            "COUNT(CASE WHEN ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL THEN 1 END) AS times "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName")

    def get_category_distribution(self):
        return db_manager.execute_query(
            "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS category, COUNT(*) AS total "
            "FROM book GROUP BY category ORDER BY total DESC")


stats_service = StatsService()
