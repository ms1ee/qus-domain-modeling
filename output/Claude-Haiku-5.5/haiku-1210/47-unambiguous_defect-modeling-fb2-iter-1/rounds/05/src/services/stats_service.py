"""System-wide statistics for administrators."""
from config.settings import LOW_STOCK_THRESHOLD
from models.book import Book
from utils.database import db_manager
from utils.errors import DatabaseError


class StatsService:
    def get_overview(self) -> dict:
        overview = {
            "total_books": 0,
            "total_copies": 0,
            "available_copies": 0,
            "total_users": 0,
            "active_loans": 0,
            "active_reservations": 0,
        }
        try:
            totals = db_manager.execute_query(
                "SELECT COUNT(*) AS books, COALESCE(SUM(NumStorage), 0) AS copies, "
                "COALESCE(SUM(NumCanBorrow), 0) AS available FROM book"
            )[0]
            overview["total_books"] = int(totals["books"])
            overview["total_copies"] = int(totals["copies"])
            overview["available_copies"] = int(totals["available"])
            overview["total_users"] = int(db_manager.execute_query("SELECT COUNT(*) AS c FROM user")[0]["c"])
            overview["active_loans"] = int(
                db_manager.execute_query("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1")[0]["c"]
            )
            overview["active_reservations"] = int(
                db_manager.execute_query("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0")[0]["c"]
            )
        except DatabaseError:
            pass
        return overview

    def get_insufficient_stock_books(self, threshold: int = LOW_STOCK_THRESHOLD) -> list[Book]:
        """Books whose currently available stock is below the threshold."""
        try:
            rows = db_manager.execute_query(
                "SELECT * FROM book WHERE NumCanBorrow < ? ORDER BY NumCanBorrow, BookName",
                (threshold,),
            )
        except DatabaseError:
            return []
        return [Book.from_row(r) for r in rows]

    def get_circulation_frequency(self) -> list[dict]:
        """Books sorted by how many times they have been circulated (descending)."""
        try:
            rows = db_manager.execute_query(
                "SELECT b.BookId, b.BookName, COUNT(u.StudentId) AS times FROM book b "
                "LEFT JOIN user_book u ON u.BookId = b.BookId AND u.BookingState = 0 "
                "AND u.BorrowTime IS NOT NULL GROUP BY b.BookId, b.BookName "
                "ORDER BY times DESC, b.BookName"
            )
        except DatabaseError:
            return []
        return [{"book_id": r["BookId"], "book_name": r["BookName"], "times": int(r["times"])} for r in rows]


stats_service = StatsService()
