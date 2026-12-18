"""System-wide statistics for administrators."""

from config.settings import LOW_STOCK_THRESHOLD
from services.borrow_service import is_overdue
from utils.database import db_manager


class StatsService:
    @staticmethod
    def _scalar(sql, params=()):
        rows = db_manager.execute_query(sql, params)
        if not rows:
            return 0
        return int(list(rows[0].values())[0] or 0)

    def get_summary(self):
        active_rows = db_manager.execute_query(
            "SELECT BorrowTime FROM user_book WHERE BorrowState = 1"
        )
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS c FROM book"),
            "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
            "available_copies": self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS c FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
            "active_loans": len(active_rows),
            "overdue_loans": sum(1 for r in active_rows if is_overdue(r["BorrowTime"])),
            "reservations": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
        }

    def get_low_stock(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose stock quantity is below the threshold."""
        return db_manager.execute_query(
            "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage ASC, BookName ASC",
            (threshold,),
        )

    def get_circulation_frequency(self):
        """Books sorted by number of times they have been borrowed (most first)."""
        return db_manager.execute_query(
            "SELECT x.BookId, COALESCE(b.BookName, '(deleted book)') AS BookName, x.Times "
            "FROM (SELECT BookId, COUNT(*) AS Times FROM ("
            "  SELECT BookId FROM borrow_history "
            "  UNION ALL SELECT BookId FROM user_book WHERE BorrowState = 1"
            ") h GROUP BY BookId) x "
            "LEFT JOIN book b ON b.BookId = x.BookId "
            "ORDER BY x.Times DESC, BookName ASC"
        )


stats_service = StatsService()
