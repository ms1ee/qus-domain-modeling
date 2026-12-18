"""System-wide statistics and chart data preparation."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager


class StatsService:
    def _count(self, sql):
        rows = db_manager.execute_query(sql)
        return int(rows[0]["c"] or 0) if rows else 0

    def get_summary(self):
        try:
            return {
                "total_books": self._count("SELECT COUNT(*) AS c FROM book"),
                "total_users": self._count("SELECT COUNT(*) AS c FROM user"),
                "active_loans": self._count("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
                "reservations": self._count("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
            }
        except DatabaseError:
            return None

    def get_low_stock_books(self):
        try:
            return db_manager.execute_query(
                "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookId",
                (LOW_STOCK_THRESHOLD,),
            )
        except DatabaseError:
            return []

    def get_circulation_frequency(self):
        try:
            return db_manager.execute_query(
                "SELECT ub.BookId AS BookId, COALESCE(b.BookName, '(removed)') AS BookName, COUNT(*) AS Times "
                "FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.BookingState = 0 GROUP BY ub.BookId ORDER BY Times DESC, ub.BookId"
            )
        except DatabaseError:
            return []

    def get_category_distribution(self):
        try:
            return db_manager.execute_query(
                "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS Category, COUNT(*) AS Total "
                "FROM book GROUP BY 1 ORDER BY Total DESC"
            )
        except DatabaseError:
            return []

    def generate_charts(self):
        """Create a bar chart (circulation) and a pie chart (categories). Returns saved paths."""
        bar = chart_generator.circulation_bar_chart(self.get_circulation_frequency())
        pie = chart_generator.category_pie_chart(self.get_category_distribution())
        return [path for path in (bar, pie) if path]


stats_service = StatsService()
