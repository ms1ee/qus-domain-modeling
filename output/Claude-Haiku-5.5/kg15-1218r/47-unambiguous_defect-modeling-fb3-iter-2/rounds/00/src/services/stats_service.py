"""System-wide statistics used by the administrator reports and charts."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.database import db_manager


class StatsService:
    @staticmethod
    def _count(sql, params=()):
        return db_manager.execute_query(sql, params)[0]["c"]

    def get_summary(self):
        return {
            "total_books": self._count("SELECT COUNT(*) AS c FROM book"),
            "total_users": self._count("SELECT COUNT(*) AS c FROM user"),
            "current_loans": self._count("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "current_reservations": self._count("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return db_manager.execute_query(
            "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, BookName", (threshold,),
        )

    def get_circulation_frequency(self):
        """Books sorted by how many times they have been circulated (descending)."""
        return db_manager.execute_query(
            "SELECT b.BookId AS BookId, b.BookName AS BookName, COUNT(ub.StudentId) AS times "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName"
        )

    def get_stock_distribution(self):
        row = db_manager.execute_query(
            "SELECT COALESCE(SUM(NumCanBorrow), 0) AS available, "
            "COALESCE(SUM(NumStorage - NumCanBorrow), 0) AS on_loan FROM book"
        )[0]
        return {"available": int(row["available"]), "on_loan": int(row["on_loan"])}

    def get_category_distribution(self):
        return db_manager.execute_query(
            "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS category, COUNT(*) AS c "
            "FROM book GROUP BY category ORDER BY c DESC"
        )


stats_service = StatsService()
