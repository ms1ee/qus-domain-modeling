"""Aggregate statistics queries for the statistics menu and charts."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.database import db_manager


class StatisticsService:
    @staticmethod
    def _scalar(sql, params=()) -> int:
        rows = db_manager.execute_query(sql, params)
        return int(rows[0]["c"] or 0) if rows else 0

    def get_summary(self) -> dict:
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS c FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
            "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
            "available_copies": self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS c FROM book"),
            "active_loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "reservations": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        rows = db_manager.execute_query(
            "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, BookId", (threshold,))
        return [{"book_name": r["BookName"], "book_id": r["BookId"],
                 "stock": int(r["NumStorage"] or 0)} for r in rows]

    def get_circulation_frequency(self):
        rows = db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(u.StudentId) AS times FROM book b "
            "LEFT JOIN user_book u ON u.BookId = b.BookId "
            "AND (u.BorrowState = 1 OR u.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookId")
        return [{"book_id": r["BookId"], "book_name": r["BookName"], "times": int(r["times"])}
                for r in rows]

    def get_category_distribution(self):
        rows = db_manager.execute_query(
            "SELECT COALESCE(Category, 'Uncategorized') AS category, COUNT(*) AS c FROM book "
            "GROUP BY COALESCE(Category, 'Uncategorized') ORDER BY c DESC")
        return [{"category": r["category"], "count": int(r["c"])} for r in rows]

    def get_stock_overview(self, limit=10):
        rows = db_manager.execute_query(
            "SELECT BookName, BookId, NumStorage, NumCanBorrow FROM book "
            "ORDER BY NumStorage DESC, BookId LIMIT ?", (int(limit),))
        return [{"book_name": r["BookName"], "book_id": r["BookId"],
                 "total": int(r["NumStorage"] or 0), "available": int(r["NumCanBorrow"] or 0)}
                for r in rows]


statistics_service = StatisticsService()
