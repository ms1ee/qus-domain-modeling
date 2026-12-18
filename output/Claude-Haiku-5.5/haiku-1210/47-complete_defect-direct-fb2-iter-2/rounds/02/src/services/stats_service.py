"""System-wide statistics queries."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.database import DB_ERRORS, db_manager, fetch_all, scalar
from utils.logger import log_error


class StatsService:
    def get_summary(self):
        """Return totals, active loans/reservations, low-stock books and circulation ranking."""
        try:
            with db_manager.connection() as conn:
                return {
                    "total_books": scalar(conn, "SELECT COUNT(*) FROM book"),
                    "total_users": scalar(conn, "SELECT COUNT(*) FROM user"),
                    "active_loans": scalar(conn, "SELECT COUNT(*) FROM user_book WHERE BorrowState = 1"),
                    "active_reservations": scalar(
                        conn,
                        "SELECT COUNT(*) FROM user_book WHERE BorrowState = 0 "
                        "AND ReturnTime IS NULL AND BookingState > 0",
                    ),
                    "low_stock": fetch_all(
                        conn,
                        "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
                        "ORDER BY NumStorage, BookName",
                        (LOW_STOCK_THRESHOLD,),
                    ),
                    "frequency": fetch_all(
                        conn,
                        "SELECT b.BookId, b.BookName, COUNT(ur.RecordId) AS Times FROM book b "
                        "LEFT JOIN user_book ur ON ur.BookId = b.BookId "
                        "AND (ur.BorrowState = 1 OR ur.ReturnTime IS NOT NULL) "
                        "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName",
                    ),
                }
        except DB_ERRORS as exc:
            log_error("STATS", str(exc))
            return None

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        try:
            with db_manager.connection() as conn:
                return fetch_all(
                    conn,
                    "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
                    "ORDER BY NumStorage, BookName",
                    (threshold,),
                )
        except DB_ERRORS as exc:
            log_error("LOW_STOCK", str(exc))
            return []

    def get_circulation_frequency(self):
        """Circulation counts per book, sorted from most to least frequent."""
        try:
            with db_manager.connection() as conn:
                return fetch_all(
                    conn,
                    "SELECT b.BookId, b.BookName, COUNT(ur.RecordId) AS Times FROM book b "
                    "LEFT JOIN user_book ur ON ur.BookId = b.BookId "
                    "AND (ur.BorrowState = 1 OR ur.ReturnTime IS NOT NULL) "
                    "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName",
                )
        except DB_ERRORS as exc:
            log_error("CIRCULATION_STATS", str(exc))
            return []

    def get_category_distribution(self):
        try:
            with db_manager.connection() as conn:
                return fetch_all(
                    conn,
                    "SELECT COALESCE(Category, 'Uncategorized') AS Category, COUNT(*) AS Count "
                    "FROM book GROUP BY COALESCE(Category, 'Uncategorized') ORDER BY Count DESC",
                )
        except DB_ERRORS as exc:
            log_error("CATEGORY_STATS", str(exc))
            return []


stats_service = StatsService()
