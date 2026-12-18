"""System-wide statistics."""
from config.settings import LOW_STOCK_THRESHOLD
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.database import DatabaseOperationError, db_manager


class StatsService:
    def get_summary(self) -> dict:
        return {
            "total_books": book_service.count_books(),
            "total_users": user_service.count_users(),
            "active_loans": borrow_service.count_active_loans(),
            "reservations": borrow_service.count_reservations(),
            "low_stock": book_service.get_low_stock_books(LOW_STOCK_THRESHOLD),
            "circulation_frequency": self.get_circulation_frequency(),
        }

    def get_circulation_frequency(self) -> list:
        """Books with their circulation counts, sorted by frequency (highest first)."""
        sql = ("SELECT b.BookId AS BookId, b.BookName AS BookName, COUNT(ub.Id) AS Times "
               "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
               "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName")
        try:
            return db_manager.execute_query(sql)
        except DatabaseOperationError:
            return []

    def get_category_distribution(self) -> list:
        sql = ("SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS CategoryName, "
               "COUNT(*) AS Total FROM book GROUP BY 1 ORDER BY Total DESC")
        try:
            return db_manager.execute_query(sql)
        except DatabaseOperationError:
            return []


stats_service = StatsService()
