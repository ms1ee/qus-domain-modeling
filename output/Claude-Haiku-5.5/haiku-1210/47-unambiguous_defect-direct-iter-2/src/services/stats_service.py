"""System-wide statistics and chart data."""
from services.book_service import book_service
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager
from utils.logger import log_error


class StatsService:
    """Aggregated statistics for administrators."""

    @staticmethod
    def _scalar(sql, params=()):
        try:
            rows = db_manager.execute_query(sql, params)
            return int(rows[0]["n"] or 0) if rows else 0
        except DatabaseError:
            return 0

    def overview(self):
        """Return an ordered mapping of headline statistics."""
        return {
            "Total books": self._scalar("SELECT COUNT(*) AS n FROM book"),
            "Total copies on shelf": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS n FROM book"),
            "Copies available for loan": self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS n FROM book"),
            "Total users": self._scalar("SELECT COUNT(*) AS n FROM user"),
            "Administrators": self._scalar("SELECT COUNT(*) AS n FROM user WHERE IsAdmin = 1"),
            "Current loans": self._scalar("SELECT COUNT(*) AS n FROM user_book WHERE BorrowState = 1"),
            "Current reservations": self._scalar("SELECT COUNT(*) AS n FROM user_book WHERE BookingState > 0"),
        }

    def circulation_frequency(self):
        """Books sorted by how often they have been circulated (most first)."""
        try:
            return db_manager.execute_query(
                "SELECT b.BookId, b.BookName, COUNT(ub.StudentId) AS Times "
                "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
                "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
                "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName"
            )
        except DatabaseError:
            return []

    def low_stock_books(self):
        return book_service.get_low_stock_books()

    def generate_chart_files(self):
        """Generate the statistics charts (PNG). Returns a list of file paths."""
        try:
            chart_generator.clean_old_charts()
            freq = self.circulation_frequency()
            circulation = [(row["BookName"], int(row["Times"] or 0)) for row in freq]
            stats = self.overview()
            available = stats["Copies available for loan"]
            on_loan = stats["Current loans"]
            return chart_generator.statistics_charts(circulation, available, on_loan)
        except Exception as exc:  # charts are optional; never crash the menu
            log_error("chart generation", repr(exc))
            return []


stats_service = StatsService()
