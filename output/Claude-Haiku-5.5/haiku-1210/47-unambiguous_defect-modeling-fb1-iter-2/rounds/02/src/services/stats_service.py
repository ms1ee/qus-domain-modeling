"""System-wide statistics for administrators."""
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager


class StatsService:
    """Aggregates counts, low-stock lists and circulation frequency."""

    def get_summary(self) -> dict:
        return {
            "total_books": book_service.count_books(),
            "total_users": user_service.count_users(),
            "active_loans": borrow_service.count_active_loans_total(),
            "active_reservations": borrow_service.count_active_reservations(),
            "low_stock": book_service.get_low_stock_books(),
        }

    def get_circulation_frequency(self) -> list:
        """Books sorted by number of circulation records (loans and reservations), descending."""
        try:
            return db_manager.execute_query(
                "SELECT b.BookId, b.BookName, COUNT(ub.StudentId) AS Times FROM book b "
                "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
                "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName ASC"
            )
        except DatabaseError:
            return []


stats_service = StatsService()
