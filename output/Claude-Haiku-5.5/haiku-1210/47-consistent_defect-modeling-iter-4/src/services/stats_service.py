"""System statistics and chart data."""
from config.settings import BUSINESS_RULES
from services.book_service import book_service
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager
from utils.logger import log_error


class StatsService:
    """Aggregates database statistics for administrators."""

    @staticmethod
    def _scalar(sql):
        rows = db_manager.execute_query(sql)
        return int(rows[0]["c"] or 0) if rows else 0

    def get_totals(self):
        """Totals for books, users, loans, reservations and copies."""
        try:
            return {
                "total_books": self._scalar("SELECT COUNT(*) AS c FROM book"),
                "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
                "active_loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
                "reservations": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
                "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
                "available_copies": self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS c FROM book"),
            }
        except DatabaseError as exc:
            log_error("stats_totals", str(exc))
            return {}

    def get_low_stock_books(self, threshold=None):
        """Dictionaries of books whose stock is below the threshold (default 5)."""
        limit = BUSINESS_RULES["low_stock_threshold"] if threshold is None else threshold
        return [book.to_dict() for book in book_service.get_low_stock_books(limit)]

    def get_circulation_frequency(self):
        """Books sorted by how often they have been borrowed (most frequent first)."""
        try:
            rows = db_manager.execute_query(
                "SELECT b.BookId AS BookId, b.BookName AS BookName, COUNT(ur.RecordId) AS Frequency "
                "FROM book b LEFT JOIN user_book ur ON ur.BookId = b.BookId AND ur.BookingState = 0 "
                "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName"
            )
        except DatabaseError as exc:
            log_error("stats_frequency", str(exc))
            return []
        return rows

    def build_charts(self):
        """Generate a bar chart (circulation frequency) and a pie chart (copy status)."""
        paths = []
        frequency = self.get_circulation_frequency()
        bar_data = [(item["BookName"][:15], item["Frequency"]) for item in frequency[:10] if item["Frequency"] > 0]
        bar_path = chart_generator.generate_circulation_bar_chart(bar_data)
        if bar_path:
            paths.append(bar_path)
        totals = self.get_totals()
        pie_path = chart_generator.generate_status_pie_chart(
            [("Available copies", totals.get("available_copies", 0)), ("On loan", totals.get("active_loans", 0))]
        )
        if pie_path:
            paths.append(pie_path)
        return paths


stats_service = StatsService()
