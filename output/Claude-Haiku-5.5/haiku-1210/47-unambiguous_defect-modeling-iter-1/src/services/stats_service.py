"""System-wide statistics for administrators."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.database import DatabaseError, db_manager


class StatsService:
    def get_overview(self):
        """Total books and users, current loans and reservations."""
        overview = {"total_books": 0, "total_users": 0, "active_loans": 0, "active_reservations": 0}
        try:
            overview["total_books"] = db_manager.execute_query("SELECT COUNT(*) AS c FROM book")[0]["c"]
            overview["total_users"] = db_manager.execute_query("SELECT COUNT(*) AS c FROM user")[0]["c"]
            overview["active_loans"] = db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"
            )[0]["c"]
            overview["active_reservations"] = db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"
            )[0]["c"]
        except (DatabaseError, IndexError):
            pass
        return overview

    def get_low_stock_books(self):
        """Books whose stock quantity is below the threshold."""
        try:
            rows = db_manager.execute_query(
                "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
                "ORDER BY NumStorage ASC, BookName ASC",
                (LOW_STOCK_THRESHOLD,),
            )
        except DatabaseError:
            return []
        return rows

    def get_circulation_frequency(self):
        """Books sorted by how many times they have been circulated (borrowed or returned)."""
        try:
            return db_manager.execute_query(
                "SELECT b.BookId, b.BookName, COUNT(ub.StudentId) AS circulations FROM book b "
                "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
                "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
                "GROUP BY b.BookId, b.BookName ORDER BY circulations DESC, b.BookName ASC"
            )
        except DatabaseError:
            return []


stats_service = StatsService()
