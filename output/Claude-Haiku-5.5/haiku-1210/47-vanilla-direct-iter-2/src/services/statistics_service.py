"""System-wide statistics for administrators."""
from config.settings import BUSINESS_RULES, DATABASE_CONFIG
from utils.database import DatabaseError, db_manager

LOAN_DAYS = BUSINESS_RULES["loan_period_days"]


class StatisticsService:
    def _scalar(self, sql, params=()):
        try:
            rows = db_manager.execute_query(sql, params)
            return rows[0]["cnt"] if rows else 0
        except DatabaseError:
            return 0

    def get_low_stock_books(self):
        threshold = BUSINESS_RULES["low_stock_threshold"]
        try:
            return db_manager.execute_query(
                "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
                "ORDER BY NumStorage, BookName",
                (threshold,),
            )
        except DatabaseError:
            return []

    def get_circulation_frequency(self, limit=None):
        sql = (
            "SELECT b.BookId, b.BookName, COUNT(ub.StudentId) AS Frequency FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName"
        )
        params = ()
        if limit is not None:
            sql += " LIMIT ?"
            params = (int(limit),)
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def get_overview(self):
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS cnt FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS cnt FROM user"),
            "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS cnt FROM book"),
            "active_loans": self._scalar(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1"
            ),
            "active_reservations": self._scalar(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE BookingState > 0"
            ),
            "overdue_loans": self._scalar(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1 "
                "AND BorrowTime < date('now', ?)",
                (f"-{LOAN_DAYS} days",),
            ),
            "low_stock": self.get_low_stock_books(),
        }


statistics_service = StatisticsService()
