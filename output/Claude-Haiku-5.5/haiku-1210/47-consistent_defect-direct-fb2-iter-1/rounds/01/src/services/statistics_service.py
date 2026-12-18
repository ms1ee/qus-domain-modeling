"""System-wide statistics and circulation analysis."""
from services.book_service import book_service
from services.borrow_service import borrow_service
from utils.database import db_manager


def _scalar(sql, params=()):
    rows = db_manager.execute_query(sql, params)
    return int(rows[0]["cnt"] or 0) if rows else 0


class StatisticsService:
    def count_books(self):
        return _scalar("SELECT COUNT(*) AS cnt FROM book")

    def count_users(self):
        return _scalar("SELECT COUNT(*) AS cnt FROM user")

    def count_active_loans(self):
        return _scalar("SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1")

    def count_reservations(self):
        return _scalar("SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 0 AND BookingState > 0")

    def circulation_frequency(self):
        """Books with their number of borrow records, sorted by frequency (descending)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.LoanId) AS Times FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName")

    def category_distribution(self):
        return db_manager.execute_query(
            "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS Category, COUNT(*) AS Total "
            "FROM book GROUP BY 1 ORDER BY Total DESC")

    def get_overview(self):
        total_copies = db_manager.execute_query(
            "SELECT COALESCE(SUM(NumStorage), 0) AS cnt FROM book")
        available = db_manager.execute_query(
            "SELECT COALESCE(SUM(NumCanBorrow), 0) AS cnt FROM book")
        return {
            "total_books": self.count_books(),
            "total_users": self.count_users(),
            "active_loans": self.count_active_loans(),
            "reservations": self.count_reservations(),
            "overdue_loans": len(borrow_service.get_overdue_loans()),
            "total_copies": int(total_copies[0]["cnt"] or 0) if total_copies else 0,
            "available_copies": int(available[0]["cnt"] or 0) if available else 0,
            "low_stock": book_service.get_low_stock_books(),
            "frequency": self.circulation_frequency(),
        }


statistics_service = StatisticsService()
