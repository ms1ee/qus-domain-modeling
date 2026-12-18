"""System-wide statistics for administrators."""

import datetime

from config.settings import BUSINESS_RULES
from utils.database import DatabaseError, db_manager


def _scalar(sql, params=()):
    return db_manager.execute_query(sql, params)[0]["v"]


class StatsService:
    """Aggregated figures computed from the database."""

    def get_overview(self):
        """Return a dict of totals, or None when the database is unavailable."""
        try:
            cutoff = (datetime.date.today()
                      - datetime.timedelta(days=BUSINESS_RULES["loan_period_days"])).isoformat()
            return {
                "total_books": _scalar("SELECT COUNT(*) AS v FROM book"),
                "total_copies": _scalar("SELECT COALESCE(SUM(NumStorage), 0) AS v FROM book"),
                "total_users": _scalar("SELECT COUNT(*) AS v FROM user"),
                "active_loans": _scalar("SELECT COUNT(*) AS v FROM user_book WHERE BorrowState = 1"),
                "reservations": _scalar("SELECT COUNT(*) AS v FROM user_book WHERE BookingState > 0"),
                "overdue_loans": _scalar(
                    "SELECT COUNT(*) AS v FROM user_book WHERE BorrowState = 1 AND BorrowTime < ?",
                    (cutoff,)),
            }
        except DatabaseError:
            return None

    def get_low_stock_books(self, threshold=None) -> list:
        """Books whose stock quantity is below the threshold (default 3)."""
        limit = BUSINESS_RULES["low_stock_threshold"] if threshold is None else threshold
        try:
            return db_manager.execute_query(
                "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
                (limit,))
        except DatabaseError:
            return []

    def get_circulation_frequency(self) -> list:
        """Every book with its circulation count, sorted from most to least circulated."""
        try:
            rows = db_manager.execute_query(
                """SELECT b.BookId, b.BookName, COUNT(u.StudentId) AS Times
                   FROM book b
                   LEFT JOIN user_book u ON u.BookId = b.BookId
                        AND (u.BorrowState = 1 OR u.ReturnTime IS NOT NULL)
                   GROUP BY b.BookId, b.BookName
                   ORDER BY Times DESC, b.BookName""")
        except DatabaseError:
            return []
        return [dict(row) for row in rows]


stats_service = StatsService()
