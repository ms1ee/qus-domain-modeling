"""System-wide statistics and chart generation."""
from config import settings
from utils.chart_generator import chart_generator
from utils.database import db_manager, DatabaseError
from utils.logger import log_error


class StatsService:
    """Aggregates catalogue, user and circulation data for administrators."""

    @staticmethod
    def _scalar(sql, params=()):
        rows = db_manager.execute_query(sql, params)
        if not rows:
            return 0
        return list(rows[0].values())[0] or 0

    def get_summary(self):
        empty = {"total_books": 0, "total_users": 0, "active_loans": 0,
                 "overdue_loans": 0, "reservations": 0, "low_stock_count": 0}
        try:
            return {
                "total_books": self._scalar("SELECT COUNT(*) FROM book"),
                "total_users": self._scalar("SELECT COUNT(*) FROM user"),
                "active_loans": self._scalar("SELECT COUNT(*) FROM user_book WHERE BorrowState = 1"),
                "overdue_loans": self._scalar(
                    "SELECT COUNT(*) FROM user_book WHERE BorrowState = 1 "
                    "AND date(BorrowTime, ?) < date('now')",
                    (f"+{settings.LOAN_PERIOD_DAYS} days",)),
                "reservations": self._scalar("SELECT COUNT(*) FROM user_book WHERE BookingState > 0"),
                "low_stock_count": self._scalar(
                    "SELECT COUNT(*) FROM book WHERE NumCanBorrow < ?", (settings.LOW_STOCK_THRESHOLD,)),
            }
        except DatabaseError:
            return empty

    def get_low_stock_books(self):
        """Books whose current stock is below the low-stock threshold."""
        try:
            return db_manager.execute_query(
                "SELECT BookId, BookName, NumCanBorrow, NumStorage FROM book "
                "WHERE NumCanBorrow < ? ORDER BY NumCanBorrow, BookId",
                (settings.LOW_STOCK_THRESHOLD,))
        except DatabaseError:
            return []

    def get_circulation_frequency(self):
        """Books sorted by how many times they have been circulated (descending)."""
        try:
            return db_manager.execute_query(
                "SELECT h.BookId, COALESCE(b.BookName, h.BookId) AS BookName, COUNT(*) AS Frequency "
                "FROM circulation_history h LEFT JOIN book b ON b.BookId = h.BookId "
                "GROUP BY h.BookId ORDER BY Frequency DESC, BookName")
        except DatabaseError:
            return []

    def get_category_distribution(self):
        try:
            return db_manager.execute_query(
                "SELECT COALESCE(Category, 'Uncategorized') AS Category, COUNT(*) AS Count "
                "FROM book GROUP BY Category ORDER BY Count DESC")
        except DatabaseError:
            return []

    def generate_charts(self):
        """Generate the circulation bar chart and the category pie chart. Returns saved paths."""
        paths = []
        try:
            frequency = self.get_circulation_frequency()
            categories = self.get_category_distribution()
        except Exception as exc:  # defensive: charts must not break the menu
            log_error("generate_charts", repr(exc))
            return paths
        bar_path = chart_generator.generate_circulation_bar_chart(frequency)
        if bar_path:
            paths.append(bar_path)
        pie_path = chart_generator.generate_category_pie_chart(categories)
        if pie_path:
            paths.append(pie_path)
        return paths

    def cleanup_charts(self):
        return chart_generator.cleanup_old_charts(settings.CHART_RETENTION_DAYS)


stats_service = StatsService()
