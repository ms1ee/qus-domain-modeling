"""System-wide statistics for administrators."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.database import db_manager


class StatisticsService:
    def get_summary(self):
        def scalar(sql):
            rows = db_manager.execute_query(sql)
            return rows[0]["cnt"] if rows else 0

        return {
            "total_books": scalar("SELECT COUNT(*) AS cnt FROM book"),
            "total_copies": scalar("SELECT COALESCE(SUM(NumStorage), 0) AS cnt FROM book"),
            "total_users": scalar("SELECT COUNT(*) AS cnt FROM user"),
            "active_loans": scalar("SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1"),
            "reservations": scalar("SELECT COUNT(*) AS cnt FROM user_book WHERE BookingState > 0"),
            "low_stock_books": len(self.get_low_stock_books()),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return db_manager.execute_query(
            "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (threshold,),
        )

    def get_circulation_frequency(self):
        """Books sorted by number of circulation records (most circulated first)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(u.BookId) AS Frequency "
            "FROM book b LEFT JOIN user_book u ON u.BookId = b.BookId "
            "AND (u.BorrowState = 1 OR u.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName"
        )


statistics_service = StatisticsService()
