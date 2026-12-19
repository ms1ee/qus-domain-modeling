"""System-wide statistics used by the administrator dashboard and charts."""

from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from utils.database import DatabaseError, db_manager


def _scalar(sql, params=()) -> int:
    rows = db_manager.execute_query(sql, params)
    return int(rows[0]["c"]) if rows else 0


class StatsService:
    """Aggregated queries over books, users and circulation records."""

    def get_overview(self) -> dict:
        overview = {"total_books": 0, "total_users": 0, "active_loans": 0,
                    "reservations": 0, "overdue_loans": 0, "insufficient_stock": []}
        try:
            overview["total_books"] = _scalar("SELECT COUNT(*) AS c FROM book")
            overview["total_users"] = _scalar("SELECT COUNT(*) AS c FROM user")
            overview["active_loans"] = _scalar(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1")
            overview["reservations"] = _scalar(
                "SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0")
            cutoff = (date.today() - timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
            overview["overdue_loans"] = _scalar(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1 AND BorrowTime < ?",
                (cutoff,))
            overview["insufficient_stock"] = self.get_insufficient_stock()
        except DatabaseError:
            pass
        return overview

    def get_insufficient_stock(self, threshold=LOW_STOCK_THRESHOLD) -> list:
        try:
            return db_manager.execute_query(
                "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
                "ORDER BY NumStorage, BookId", (threshold,))
        except DatabaseError:
            return []

    def get_circulation_frequency(self) -> list:
        """Books sorted by how many times they were borrowed (highest first)."""
        try:
            return db_manager.execute_query(
                "SELECT b.BookId AS BookId, b.BookName AS BookName, COUNT(ub.RecordId) AS Times "
                "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
                "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookId")
        except DatabaseError:
            return []

    def get_category_distribution(self) -> list:
        try:
            return db_manager.execute_query(
                "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS Category, "
                "COUNT(*) AS Count FROM book "
                "GROUP BY COALESCE(NULLIF(Category, ''), 'Uncategorized') ORDER BY Count DESC")
        except DatabaseError:
            return []


stats_service = StatsService()
