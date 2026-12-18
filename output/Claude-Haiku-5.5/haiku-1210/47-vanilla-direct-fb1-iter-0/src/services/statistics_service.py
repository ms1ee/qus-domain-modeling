"""System-wide statistics and circulation reports."""

from config.settings import LIBRARY_RULES
from services.borrow_service import due_info
from utils.database import db_manager


class StatisticsService:
    """Read-only statistics queries used by the administrator menus and charts."""

    @staticmethod
    def _scalar(sql, params=()):
        rows = db_manager.execute_query(sql, params)
        return int(rows[0]["n"] or 0) if rows else 0

    def get_overview(self):
        return {
            "total_titles": self._scalar("SELECT COUNT(*) AS n FROM book"),
            "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS n FROM book"),
            "available_copies": self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS n FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS n FROM user"),
            "active_loans": self._scalar("SELECT COUNT(*) AS n FROM user_book WHERE BorrowState = 1"),
            "active_reservations": self._scalar(
                "SELECT COUNT(*) AS n FROM user_book WHERE BookingState > 0"
            ),
        }

    def get_low_stock_books(self):
        """Books whose stock quantity is below the configured threshold."""
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, BookName",
            (LIBRARY_RULES["low_stock_threshold"],),
        )

    def get_circulation_frequency(self, limit=None):
        """Books sorted by how often they have been circulated (highest first)."""
        rows = db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.BookId) AS times "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName ASC"
        )
        return rows[:limit] if limit else rows

    def get_active_loans(self):
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime "
            "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime"
        )
        result = []
        for row in rows:
            due, overdue = due_info(row["BorrowTime"])
            result.append({**row, "due_date": due, "overdue": overdue})
        return result

    def get_reservation_queues(self):
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, ub.StudentId, u.Name, ub.BookingState "
            "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookingState > 0 ORDER BY b.BookName, ub.BookingState"
        )


statistics_service = StatisticsService()
