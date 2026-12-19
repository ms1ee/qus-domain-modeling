"""System-wide statistics queries used by the statistics menu and charts."""
import datetime

from config.settings import LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from utils.database import db_manager


class StatsService:
    """Read-only statistical queries."""

    def _scalar(self, sql, params=()):
        rows = db_manager.execute_query(sql, params)
        if not rows:
            return 0
        return int(rows[0]["c"] or 0)

    def get_summary(self):
        cutoff = (datetime.date.today() - datetime.timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS c FROM book"),
            "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
            "current_loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "overdue_loans": self._scalar(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1 AND BorrowTime < ?", (cutoff,)
            ),
            "reservations": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose currently available stock is below the threshold."""
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumCanBorrow AS CurrentStock FROM book "
            "WHERE NumCanBorrow < ? ORDER BY NumCanBorrow, BookId",
            (threshold,),
        )

    def get_circulation_frequency(self):
        """Books sorted by circulation frequency (descending)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.BookId) AS CirculationCount "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY CirculationCount DESC, b.BookName"
        )

    def get_category_distribution(self):
        """Total stock grouped by category."""
        return db_manager.execute_query(
            "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS Category, "
            "SUM(NumStorage) AS TotalStock FROM book GROUP BY 1 ORDER BY TotalStock DESC"
        )


stats_service = StatsService()
