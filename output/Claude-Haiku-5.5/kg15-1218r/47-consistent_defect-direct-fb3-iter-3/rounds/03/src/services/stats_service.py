"""System-wide statistics for administrators."""
import datetime

from config.settings import LOAN_DAYS, LOW_STOCK_THRESHOLD
from utils.database import db_manager


def _one(sql, params=()):
    rows = db_manager.execute_query(sql, params)
    return rows[0] if rows else {}


class StatsService:
    """Aggregated statistics derived from the database."""

    def get_summary(self):
        books = _one("SELECT COUNT(*) AS titles, COALESCE(SUM(NumStorage), 0) AS copies, "
                     "COALESCE(SUM(NumCanBorrow), 0) AS available FROM book")
        users = _one("SELECT COUNT(*) AS total FROM user")
        loans = _one("SELECT COUNT(*) AS total FROM user_book WHERE BorrowState = 1")
        reservations = _one("SELECT COUNT(*) AS total FROM user_book "
                            "WHERE BorrowState = 0 AND BookingState > 0")
        return {
            "total_books": books.get("titles", 0) or 0,
            "total_copies": books.get("copies", 0) or 0,
            "available_copies": books.get("available", 0) or 0,
            "total_users": users.get("total", 0) or 0,
            "active_loans": loans.get("total", 0) or 0,
            "active_reservations": reservations.get("total", 0) or 0,
            "overdue_loans": len(self.get_overdue_loans()),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose stock quantity is below the threshold."""
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, BookName", (threshold,)
        )

    def get_circulation_frequency(self):
        """Books sorted by how often they have circulated (most first)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.RecordId) AS CirculationCount FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "GROUP BY b.BookId, b.BookName ORDER BY CirculationCount DESC, b.BookName"
        )

    def get_overdue_loans(self):
        cutoff = (datetime.date.today() - datetime.timedelta(days=LOAN_DAYS)).isoformat()
        return db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 AND ub.BorrowTime < ? ORDER BY ub.BorrowTime", (cutoff,)
        )


stats_service = StatsService()
