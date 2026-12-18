"""System statistics: summary counts, low stock, circulation frequency, active lists."""
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from services.borrow_service import annotate_records
from utils.database import ACTIVE_LOAN_CONDITION, ACTIVE_RESERVATION_CONDITION, db_manager


class StatsService:
    """Read-only statistics queries."""

    @staticmethod
    def _scalar(sql, params=()):
        rows = db_manager.execute_query(sql, params)
        if not rows:
            return 0
        return rows[0]["value"] or 0

    def get_summary(self):
        overdue_cutoff = (date.today() - timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS value FROM book"),
            "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS value FROM book"),
            "available_copies": self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS value FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS value FROM user"),
            "current_loans": self._scalar(
                f"SELECT COUNT(*) AS value FROM user_book WHERE {ACTIVE_LOAN_CONDITION}"),
            "overdue_loans": self._scalar(
                f"SELECT COUNT(*) AS value FROM user_book WHERE {ACTIVE_LOAN_CONDITION} "
                f"AND BorrowTime < ?", (overdue_cutoff,)),
            "reservations": self._scalar(
                f"SELECT COUNT(*) AS value FROM user_book WHERE {ACTIVE_RESERVATION_CONDITION}"),
            "low_stock_count": self._scalar(
                "SELECT COUNT(*) AS value FROM book WHERE NumStorage < ?", (LOW_STOCK_THRESHOLD,)),
        }

    def get_low_stock_books(self):
        """Books whose stock quantity is below the threshold."""
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, BookName",
            (LOW_STOCK_THRESHOLD,),
        )

    def get_circulation_frequency(self):
        """Books sorted by how often they have been borrowed (most first)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.id) AS times FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookId"
        )

    def get_active_loans(self):
        rows = db_manager.execute_query(
            "SELECT ub.id, ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime, "
            "ub.BorrowState, ub.ReturnTime, ub.BookingState FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.id"
        )
        return annotate_records(rows)

    def get_pending_reservations(self):
        return db_manager.execute_query(
            "SELECT ub.id, ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime, "
            "ub.BorrowState, ub.ReturnTime, ub.BookingState FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId JOIN book b ON b.BookId = ub.BookId "
            f"WHERE {ACTIVE_RESERVATION_CONDITION} ORDER BY ub.BookId, ub.BookingState"
        )


stats_service = StatsService()
