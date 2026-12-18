"""System-wide statistics."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.database import DatabaseError, db_manager


class StatsService:
    def get_overview(self) -> dict:
        try:
            row = db_manager.execute_query(
                "SELECT (SELECT COUNT(*) FROM book) AS total_books, "
                "(SELECT COUNT(*) FROM user) AS total_users, "
                "(SELECT COUNT(*) FROM user_book WHERE BorrowState = 1) AS active_loans, "
                "(SELECT COUNT(*) FROM user_book WHERE BookingState > 0) AS active_reservations"
            )[0]
            return {key: int(value or 0) for key, value in row.items()}
        except (DatabaseError, IndexError):
            return {"total_books": 0, "total_users": 0, "active_loans": 0, "active_reservations": 0}

    def get_low_stock_books(self, threshold: int = LOW_STOCK_THRESHOLD) -> list:
        try:
            return db_manager.execute_query(
                "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
                (int(threshold),),
            )
        except DatabaseError:
            return []

    def get_circulation_frequency(self) -> list:
        """Books sorted by number of circulation records (descending)."""
        try:
            return db_manager.execute_query(
                "SELECT b.BookName, b.BookId, COUNT(ub.BookId) AS Times FROM book b "
                "LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
                "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName"
            )
        except DatabaseError:
            return []


stats_service = StatsService()
