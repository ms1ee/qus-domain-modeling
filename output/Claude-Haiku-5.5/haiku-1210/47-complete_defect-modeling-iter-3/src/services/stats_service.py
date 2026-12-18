"""System-wide statistics queries."""
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from utils.database import DatabaseError, db_manager


class StatsService:
    def _scalar(self, sql, params=()):
        rows = db_manager.execute_query(sql, params)
        return int(rows[0]["cnt"] or 0) if rows else 0

    def get_summary(self):
        """Key counts for the statistics screen."""
        cutoff = (date.today() - timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        try:
            return {
                "total_books": self._scalar("SELECT COUNT(*) AS cnt FROM book"),
                "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS cnt FROM book"),
                "available_copies": self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS cnt FROM book"),
                "total_users": self._scalar("SELECT COUNT(*) AS cnt FROM user"),
                "active_loans": self._scalar("SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1"),
                "overdue_loans": self._scalar(
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1 AND BorrowTime < ?",
                    (cutoff,),
                ),
                "active_reservations": self._scalar(
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BookingState > 0"
                ),
            }
        except DatabaseError:
            return {}

    def low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """List of dicts: book_id, book_name, stock (books with stock below the threshold)."""
        try:
            rows = db_manager.execute_query(
                "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
                "ORDER BY NumStorage, BookName",
                (threshold,),
            )
        except DatabaseError:
            return []
        return [{"book_id": r["BookId"], "book_name": r["BookName"], "stock": r["NumStorage"]} for r in rows]

    def circulation_frequency(self, limit=None):
        """Books sorted by circulation frequency (descending). Each item: book_id, book_name, times."""
        sql = (
            "SELECT b.BookId AS book_id, b.BookName AS book_name, COUNT(u.LoanId) AS times "
            "FROM book b LEFT JOIN user_book u ON u.BookId = b.BookId AND u.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName"
        )
        params = []
        if limit:
            sql += " LIMIT ?"
            params.append(int(limit))
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def category_distribution(self):
        """List of dicts: category, count."""
        try:
            rows = db_manager.execute_query(
                "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS category, "
                "COUNT(*) AS cnt FROM book GROUP BY category ORDER BY cnt DESC"
            )
        except DatabaseError:
            return []
        return [{"category": r["category"], "count": r["cnt"]} for r in rows]


stats_service = StatsService()
