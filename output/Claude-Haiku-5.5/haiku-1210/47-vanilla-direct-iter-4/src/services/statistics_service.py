"""System-wide statistics for administrators."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.database import DatabaseError, db_manager


class StatisticsService:
    """Aggregates totals, low-stock warnings and circulation frequency."""

    def get_totals(self):
        """Return counts of books, users, active loans and reservations."""
        totals = {"books": 0, "users": 0, "active_loans": 0, "reservations": 0}
        try:
            totals["books"] = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM book")[0]["cnt"]
            totals["users"] = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user")[0]["cnt"]
            totals["active_loans"] = db_manager.execute_query(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1"
            )[0]["cnt"]
            totals["reservations"] = db_manager.execute_query(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE BookingState > 0"
            )[0]["cnt"]
        except DatabaseError:
            pass
        return totals

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Return books whose stock quantity is below the threshold."""
        try:
            return db_manager.execute_query(
                "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? "
                "ORDER BY NumStorage, BookName",
                (threshold,),
            )
        except DatabaseError:
            return []

    def get_circulation_frequency(self):
        """Return every book with its circulation count, sorted by frequency (descending)."""
        try:
            return db_manager.execute_query(
                "SELECT b.BookId, b.BookName, COUNT(h.LoanId) AS Frequency FROM book b "
                "LEFT JOIN loan_history h ON h.BookId = b.BookId "
                "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName"
            )
        except DatabaseError:
            return []


statistics_service = StatisticsService()
