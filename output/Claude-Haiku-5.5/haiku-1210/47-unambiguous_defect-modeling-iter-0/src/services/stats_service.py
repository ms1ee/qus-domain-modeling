"""System-wide statistics for administrators."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.database import DatabaseError, db_manager
from utils.logger import log_error


class StatsService:
    @staticmethod
    def _scalar(sql, params=()):
        rows = db_manager.execute_query(sql, params)
        if not rows:
            return 0
        value = list(rows[0].values())[0]
        return int(value or 0)

    def get_summary(self):
        summary = {"total_books": 0, "total_copies": 0, "total_users": 0,
                   "current_loans": 0, "reservations": 0}
        try:
            summary["total_books"] = self._scalar("SELECT COUNT(*) AS v FROM book")
            summary["total_copies"] = self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS v FROM book")
            summary["total_users"] = self._scalar("SELECT COUNT(*) AS v FROM user")
            summary["current_loans"] = self._scalar("SELECT COUNT(*) AS v FROM user_book WHERE BorrowState = 1")
            summary["reservations"] = self._scalar("SELECT COUNT(*) AS v FROM user_book WHERE BookingState > 0")
        except DatabaseError as exc:
            log_error("get_summary", str(exc))
        return summary

    def get_low_stock_books(self):
        try:
            return db_manager.execute_query(
                "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? "
                "ORDER BY NumStorage, BookName",
                (LOW_STOCK_THRESHOLD,),
            )
        except DatabaseError as exc:
            log_error("get_low_stock_books", str(exc))
            return []

    def get_circulation_frequency(self):
        """Books sorted by how many times they have been borrowed (most frequent first)."""
        try:
            return db_manager.execute_query(
                "SELECT b.BookName, b.BookId, "
                "COALESCE(SUM(CASE WHEN ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL "
                "THEN 1 ELSE 0 END), 0) AS Frequency "
                "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
                "GROUP BY b.BookId, b.BookName "
                "ORDER BY Frequency DESC, b.BookName"
            )
        except DatabaseError as exc:
            log_error("get_circulation_frequency", str(exc))
            return []

    def get_loan_status(self):
        """Return (copies currently on loan, copies currently available)."""
        try:
            on_loan = self._scalar("SELECT COUNT(*) AS v FROM user_book WHERE BorrowState = 1")
            available = self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS v FROM book")
            return on_loan, available
        except DatabaseError as exc:
            log_error("get_loan_status", str(exc))
            return 0, 0

    def get_stock_rows(self, limit=15):
        try:
            return db_manager.execute_query(
                "SELECT BookName, BookId, NumStorage FROM book ORDER BY NumStorage DESC, BookName LIMIT ?",
                (limit,),
            )
        except DatabaseError as exc:
            log_error("get_stock_rows", str(exc))
            return []


stats_service = StatsService()
