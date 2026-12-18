"""System-wide statistics for administrators."""
import sqlite3

from services.book_service import book_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.database import db_manager
from utils.logger import log_error


class StatsService:
    def get_summary(self):
        """Totals for books, users, active loans and reservations."""
        return {
            "total_books": book_service.count_books(),
            "total_users": user_service.count_users(),
            "active_loans": borrow_service.count_active_loans(),
            "reservations": borrow_service.count_reservations(),
        }

    def get_low_stock_books(self, threshold=3):
        """Books with stock quantity below the threshold (title and current stock)."""
        return book_service.get_low_stock_books(threshold)

    def get_circulation_frequency(self):
        """All books sorted by circulation frequency (descending)."""
        try:
            return db_manager.execute_query(
                "SELECT b.BookId AS BookId, b.BookName AS BookName, COUNT(ub.StudentId) AS Frequency "
                "FROM book b LEFT JOIN user_book ub ON b.BookId = ub.BookId "
                "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName ASC"
            )
        except sqlite3.Error as exc:
            log_error("circulation_frequency", str(exc))
            return []


stats_service = StatsService()
