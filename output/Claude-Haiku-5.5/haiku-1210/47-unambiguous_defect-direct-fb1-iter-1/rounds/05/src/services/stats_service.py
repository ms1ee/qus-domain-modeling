"""System-wide statistics used by the administrator reports and charts."""
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.database import DB_ERRORS, db_manager
from config.settings import LOW_STOCK_THRESHOLD


class StatsService:
    def get_overview(self):
        return {
            "total_books": book_service.count_books(),
            "total_users": user_service.count_users(),
            "active_loans": borrow_service.get_loan_count(),
            "reservations": borrow_service.get_reservation_count(),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return book_service.get_low_stock_books(threshold)

    def get_circulation_frequency(self):
        """Books sorted by circulation frequency (number of borrow records), highest first."""
        try:
            return db_manager.execute_query(
                "SELECT b.BookId, b.BookName, COUNT(ub.StudentId) AS Frequency "
                "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
                "GROUP BY b.BookId, b.BookName "
                "ORDER BY Frequency DESC, b.BookName"
            )
        except DB_ERRORS:
            return []

    def get_category_distribution(self):
        try:
            return db_manager.execute_query(
                "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS Category, "
                "COUNT(*) AS Count FROM book GROUP BY 1 ORDER BY Count DESC"
            )
        except DB_ERRORS:
            return []

    def get_copy_status(self):
        try:
            rows = db_manager.execute_query(
                "SELECT COALESCE(SUM(NumStorage), 0) AS total, COALESCE(SUM(NumCanBorrow), 0) AS available FROM book"
            )
            return {"total": rows[0]["total"], "available": rows[0]["available"]}
        except DB_ERRORS:
            return {"total": 0, "available": 0}


stats_service = StatsService()
