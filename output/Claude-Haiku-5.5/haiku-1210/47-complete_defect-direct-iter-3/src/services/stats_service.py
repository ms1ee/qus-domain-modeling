"""System-wide statistics used by the administrator dashboard and charts."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.database import DatabaseError, db_manager


class StatsService:
    """Aggregated queries over the book, user and user_book tables."""

    @staticmethod
    def _scalar(sql, params=()):
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseError:
            return 0
        return int(rows[0]["cnt"] or 0) if rows else 0

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        try:
            return db_manager.execute_query(
                "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
                (threshold,),
            )
        except DatabaseError:
            return []

    def get_circulation_frequency(self, limit=None):
        """Books sorted by how many times they have been borrowed (most first)."""
        sql = (
            "SELECT b.BookId, b.BookName, COUNT(ub.rowid) AS Frequency "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName"
        )
        params = ()
        if limit is not None:
            sql += " LIMIT ?"
            params = (limit,)
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def get_category_distribution(self):
        try:
            return db_manager.execute_query(
                "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorised') AS Category, COUNT(*) AS Count "
                "FROM book GROUP BY 1 ORDER BY Count DESC"
            )
        except DatabaseError:
            return []

    def get_overview(self):
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS cnt FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS cnt FROM user"),
            "total_stock": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS cnt FROM book"),
            "active_loans": self._scalar("SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1"),
            "active_reservations": self._scalar(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 0 AND BookingState > 0"
            ),
            "low_stock": self.get_low_stock_books(),
            "circulation": self.get_circulation_frequency(),
        }


stats_service = StatsService()
