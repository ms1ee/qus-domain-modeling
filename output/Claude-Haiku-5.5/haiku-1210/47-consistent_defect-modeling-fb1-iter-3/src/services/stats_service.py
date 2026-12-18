"""System-wide statistics for administrators."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.database import db_manager


class StatsService:

    def get_overview(self) -> dict:
        return {
            "Total book titles": db_manager.execute_scalar("SELECT COUNT(*) FROM book"),
            "Total copies in stock": db_manager.execute_scalar("SELECT COALESCE(SUM(NumStorage), 0) FROM book"),
            "Copies available now": db_manager.execute_scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) FROM book"),
            "Total users": db_manager.execute_scalar("SELECT COUNT(*) FROM user"),
            "Current loans": db_manager.execute_scalar("SELECT COUNT(*) FROM user_book WHERE BorrowState = 1"),
            "Current reservations": db_manager.execute_scalar("SELECT COUNT(*) FROM user_book WHERE BookingState > 0"),
            f"Low-stock titles (< {LOW_STOCK_THRESHOLD} copies)": db_manager.execute_scalar(
                "SELECT COUNT(*) FROM book WHERE NumStorage < ?", (LOW_STOCK_THRESHOLD,)
            ),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (threshold,),
        )

    def get_circulation_frequency(self):
        """Books sorted by how many circulation records they have (descending)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.RecordId) AS Times FROM book b "
            "LEFT JOIN user_book ub ON b.BookId = ub.BookId "
            "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName"
        )


stats_service = StatsService()
