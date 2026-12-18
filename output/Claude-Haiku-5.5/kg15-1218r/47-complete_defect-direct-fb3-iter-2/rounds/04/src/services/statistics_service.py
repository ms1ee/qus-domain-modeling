"""System statistics: summary counts, low stock, circulation frequency and charts."""

from config.settings import BUSINESS_CONFIG
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager

LOAN_PERIOD_DAYS = BUSINESS_CONFIG["loan_period_days"]


class StatisticsService:
    @staticmethod
    def _scalar(sql, params=()):
        try:
            rows = db_manager.execute_query(sql, params)
            return int(rows[0]["cnt"]) if rows else 0
        except DatabaseError:
            return 0

    def get_summary(self):
        overdue_sql = (
            "SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1 "
            "AND date(BorrowTime, ?) < date('now')"
        )
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS cnt FROM book"),
            "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS cnt FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS cnt FROM user"),
            "active_loans": self._scalar("SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1"),
            "active_reservations": self._scalar(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 0 AND BookingState > 0"
            ),
            "overdue_loans": self._scalar(overdue_sql, (f"+{LOAN_PERIOD_DAYS} days",)),
        }

    def get_low_stock_books(self, threshold=None):
        """Books whose stock quantity is below the threshold (default 3)."""
        limit = BUSINESS_CONFIG["low_stock_threshold"] if threshold is None else threshold
        sql = (
            "SELECT BookName AS book_name, BookId AS book_id, NumStorage AS stock, NumCanBorrow AS available "
            "FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName"
        )
        try:
            return db_manager.execute_query(sql, (limit,))
        except DatabaseError:
            return []

    def get_circulation_frequency(self):
        """Books sorted by number of times they have been borrowed (most first)."""
        sql = (
            "SELECT b.BookName AS book_name, b.BookId AS book_id, COUNT(ub.Id) AS times "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName"
        )
        try:
            return db_manager.execute_query(sql)
        except DatabaseError:
            return []

    def get_category_distribution(self):
        sql = (
            "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS category, COUNT(*) AS count "
            "FROM book GROUP BY category ORDER BY count DESC, category"
        )
        try:
            return db_manager.execute_query(sql)
        except DatabaseError:
            return []

    def generate_charts(self):
        """Generate statistical PNG charts from database results. Returns list of file paths."""
        frequency = self.get_circulation_frequency()
        categories = self.get_category_distribution()
        return chart_generator.generate_statistics_charts(frequency, categories)


statistics_service = StatisticsService()
