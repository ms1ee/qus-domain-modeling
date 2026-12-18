"""System-wide statistics for administrators."""
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from utils.database import db_manager


def _scalar(sql, params=()):
    rows = db_manager.execute_query(sql, params)
    if not rows:
        return 0
    return rows[0]["c"] or 0


class StatsService:
    def get_summary(self):
        cutoff = (date.today() - timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        active_loans = _scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1")
        available = _scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS c FROM book")
        # Total copies = copies on the shelf + copies currently on loan.
        total_copies = _scalar("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book") + active_loans
        return {
            "total_books": _scalar("SELECT COUNT(*) AS c FROM book"),
            "total_users": _scalar("SELECT COUNT(*) AS c FROM user"),
            "active_loans": active_loans,
            "overdue_loans": _scalar(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1 AND BorrowTime < ?",
                (cutoff,)),
            "reservations": _scalar("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
            "total_copies": total_copies,
            "available_copies": available,
            "on_loan_copies": total_copies - available,
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose current stock quantity is below the threshold."""
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumCanBorrow AS NumCanBorrow FROM book "
            "WHERE NumCanBorrow < ? ORDER BY NumCanBorrow, BookName", (threshold,))

    def get_circulation_frequency(self):
        """Books sorted by how many times they have been borrowed (descending)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.BookId) AS times FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName")


stats_service = StatsService()
