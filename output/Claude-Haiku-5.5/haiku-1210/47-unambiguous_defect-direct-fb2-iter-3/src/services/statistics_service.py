"""System-wide statistics for administrators."""
from config import settings
from services.book_service import book_service
from services.borrow_service import due_date_for
from utils.database import DatabaseError, db_manager


class StatisticsService:
    """Aggregated counts and lists used by the statistics menu and charts."""

    @staticmethod
    def _scalar(sql, params=()):
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseError:
            return 0
        return int(rows[0]["cnt"] or 0) if rows else 0

    def get_summary(self):
        """Return totals for books, copies, users, loans, reservations and overdue loans."""
        summary = {
            "total_books": self._scalar("SELECT COUNT(*) AS cnt FROM book"),
            "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS cnt FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS cnt FROM user"),
            "active_loans": self._scalar("SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1"),
            "active_reservations": self._scalar("SELECT COUNT(*) AS cnt FROM user_book WHERE BookingState > 0"),
            "overdue_loans": 0,
        }
        try:
            loans = db_manager.execute_query("SELECT BorrowTime FROM user_book WHERE BorrowState = 1")
            summary["overdue_loans"] = sum(1 for loan in loans if due_date_for(loan["BorrowTime"])[1])
        except DatabaseError:
            pass
        return summary

    def get_low_stock_books(self):
        """Books whose stock quantity is below the low-stock threshold."""
        try:
            return db_manager.execute_query(
                "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
                (settings.LOW_STOCK_THRESHOLD,),
            )
        except DatabaseError:
            return []

    def get_circulation_frequency(self):
        """Books sorted by circulation frequency (descending)."""
        return book_service.get_circulation_frequency()


statistics_service = StatisticsService()
