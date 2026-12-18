"""System-wide statistics for administrators."""

import datetime

from config.settings import LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from utils.database import DB_ERRORS, db_manager


class StatsService:
    """Read-only statistics queries."""

    @staticmethod
    def _query(sql, params=()):
        try:
            return db_manager.execute_query(sql, params)
        except DB_ERRORS:
            return []

    def _count(self, sql, params=()) -> int:
        rows = self._query(sql, params)
        return int(rows[0]["n"]) if rows else 0

    def get_summary(self) -> dict:
        """Totals for books, users, loans, reservations, and overdue items."""
        books = self._query(
            "SELECT COUNT(*) AS titles, COALESCE(SUM(NumStorage), 0) AS copies, "
            "COALESCE(SUM(NumCanBorrow), 0) AS available FROM book"
        )
        cutoff = (datetime.date.today() - datetime.timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        return {
            "total_titles": int(books[0]["titles"]) if books else 0,
            "total_copies": int(books[0]["copies"]) if books else 0,
            "available_copies": int(books[0]["available"]) if books else 0,
            "total_users": self._count("SELECT COUNT(*) AS n FROM user"),
            "active_loans": self._count("SELECT COUNT(*) AS n FROM user_book WHERE BorrowState = 1"),
            "reservations": self._count("SELECT COUNT(*) AS n FROM user_book WHERE BookingState > 0"),
            "overdue_loans": self._count(
                "SELECT COUNT(*) AS n FROM user_book WHERE BorrowState = 1 AND BorrowTime < ?",
                (cutoff,),
            ),
            "low_stock_titles": len(self.get_low_stock_books()),
        }

    def get_low_stock_books(self, threshold: int = LOW_STOCK_THRESHOLD) -> list:
        """Books whose stock quantity is below the threshold."""
        return self._query(
            "SELECT BookName, BookId, NumStorage, NumCanBorrow FROM book "
            "WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (threshold,),
        )

    def get_circulation_frequency(self, limit=None) -> list:
        """Books sorted by how many times they have been circulated (most first)."""
        return self._query(
            "SELECT b.BookId, b.BookName, COUNT(ub.RecordId) AS times FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName LIMIT ?",
            (limit if limit else -1,),
        )


stats_service = StatsService()
