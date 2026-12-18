"""System-wide statistics queries."""
from datetime import date, timedelta

from config import settings
from utils.database import db_manager


def _scalar(sql, params=()):
    value = db_manager.fetch_scalar(sql, params)
    return 0 if value is None else value


class StatsService:
    """Provides summary, low-stock, circulation frequency and category statistics."""

    def get_summary(self):
        cutoff = (date.today() - timedelta(days=settings.LOAN_PERIOD_DAYS)).isoformat()
        return {
            "total_books": _scalar("SELECT COUNT(*) FROM book"),
            "total_copies": _scalar("SELECT COALESCE(SUM(NumStorage), 0) FROM book"),
            "total_users": _scalar("SELECT COUNT(*) FROM user"),
            "active_loans": _scalar("SELECT COUNT(*) FROM user_book WHERE BorrowState = 1"),
            "overdue_loans": _scalar(
                "SELECT COUNT(*) FROM user_book WHERE BorrowState = 1 AND BorrowTime < ?", (cutoff,)
            ),
            "active_reservations": _scalar(
                "SELECT COUNT(*) FROM user_book WHERE BorrowState = 0 AND BookingState > 0"
            ),
        }

    def get_low_stock_books(self, threshold=None):
        limit = settings.LOW_STOCK_THRESHOLD if threshold is None else threshold
        return db_manager.execute_query(
            "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, BookName",
            (limit,),
        )

    def get_circulation_frequency(self):
        """Books sorted by number of borrow records (highest first)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.id) AS Times FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName"
        )

    def get_category_distribution(self):
        return db_manager.execute_query(
            "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS Category, "
            "COUNT(*) AS Count FROM book GROUP BY 1 ORDER BY Count DESC, Category"
        )


stats_service = StatsService()
