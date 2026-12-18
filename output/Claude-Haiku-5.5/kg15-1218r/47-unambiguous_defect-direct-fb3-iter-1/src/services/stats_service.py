"""System-wide statistics for administrators."""

from config.settings import LOW_STOCK_THRESHOLD
from services.borrow_service import borrow_service
from utils.database import db_manager


def _count(sql, params=()):
    rows = db_manager.execute_query(sql, params)
    return int(rows[0]["c"] or 0) if rows else 0


class StatsService:
    """Aggregated figures used by the statistics screen and charts."""

    def get_counts(self):
        return {
            "books": _count("SELECT COUNT(*) AS c FROM book"),
            "users": _count("SELECT COUNT(*) AS c FROM user"),
            "active_loans": _count("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "reservations": _count("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
        }

    def get_system_statistics(self):
        counts = self.get_counts()
        low_stock = db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, BookName",
            (LOW_STOCK_THRESHOLD,),
        )
        circulation = db_manager.execute_query(
            "SELECT ub.BookId, b.BookName, COUNT(*) AS Frequency FROM user_book ub "
            "JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL "
            "GROUP BY ub.BookId, b.BookName ORDER BY Frequency DESC, b.BookName"
        )
        counts["overdue"] = len(borrow_service.get_overdue_loans())
        return {**counts, "low_stock": low_stock, "circulation": circulation}


stats_service = StatsService()
