"""System-wide statistics and chart generation based on database queries."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatsService:
    def get_overview(self) -> dict:
        rows = db_manager.execute_query(
            """SELECT
                (SELECT COUNT(*) FROM book) AS total_books,
                (SELECT COUNT(*) FROM user) AS total_users,
                (SELECT COUNT(*) FROM user_book WHERE BorrowState = 1) AS active_loans,
                (SELECT COUNT(*) FROM user_book WHERE BookingState > 0) AS reservations,
                (SELECT COALESCE(SUM(NumStorage), 0) FROM book) AS total_copies,
                (SELECT COALESCE(SUM(NumCanBorrow), 0) FROM book) AS available_copies"""
        )
        return rows[0]

    def get_low_stock_books(self, threshold: int = LOW_STOCK_THRESHOLD) -> list:
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (threshold,),
        )

    def get_circulation_frequency(self) -> list:
        """Number of borrow records per book, sorted by frequency (descending)."""
        return db_manager.execute_query(
            """SELECT b.BookId, b.BookName, COUNT(ub.StudentId) AS times
               FROM book b
               LEFT JOIN user_book ub
                 ON ub.BookId = b.BookId AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL)
               GROUP BY b.BookId, b.BookName
               ORDER BY times DESC, b.BookName"""
        )

    def get_category_distribution(self) -> list:
        return db_manager.execute_query(
            "SELECT COALESCE(Category, 'Uncategorized') AS category, COUNT(*) AS count "
            "FROM book GROUP BY category ORDER BY count DESC"
        )

    def generate_charts(self) -> list:
        """Generate PNG charts from current database data. Returns the saved file paths."""
        stock_rows = db_manager.execute_query(
            "SELECT BookName, NumStorage FROM book ORDER BY NumStorage DESC, BookName LIMIT 10"
        )
        frequency = self.get_circulation_frequency()
        overview = self.get_overview()
        candidates = [
            chart_generator.generate_stock_bar_chart(stock_rows),
            chart_generator.generate_circulation_pie_chart(frequency),
            chart_generator.generate_loan_status_bar_chart(overview),
        ]
        return [path for path in candidates if path]


stats_service = StatsService()
