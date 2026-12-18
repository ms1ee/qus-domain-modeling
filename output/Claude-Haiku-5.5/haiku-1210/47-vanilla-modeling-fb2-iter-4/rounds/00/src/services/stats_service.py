"""System-wide statistics and chart data."""
from config.settings import CHART_RETENTION_DAYS, LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager


class StatsService:
    """Read-only statistics computed from the database."""

    @staticmethod
    def _scalar(sql):
        try:
            rows = db_manager.execute_query(sql)
            return int(rows[0]["c"] or 0) if rows else 0
        except DatabaseError:
            return 0

    def get_summary(self):
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS c FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
            "active_loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "reservations": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose stock quantity is below the threshold."""
        try:
            return db_manager.execute_query(
                "SELECT BookId, BookName, NumStorage, NumCanBorrow FROM book "
                "WHERE NumStorage < ? ORDER BY NumStorage ASC, BookName ASC",
                (threshold,),
            )
        except DatabaseError:
            return []

    def get_circulation_frequency(self):
        """Books with their number of circulation records, sorted by frequency (descending)."""
        try:
            rows = db_manager.execute_query(
                "SELECT b.BookId AS book_id, b.BookName AS book_name, COUNT(ub.StudentId) AS frequency "
                "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
                "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
                "GROUP BY b.BookId, b.BookName ORDER BY frequency DESC, b.BookName ASC"
            )
        except DatabaseError:
            return []
        return rows

    def get_availability_breakdown(self):
        """Return (available_copies, copies_on_loan)."""
        try:
            row = db_manager.execute_query(
                "SELECT COALESCE(SUM(NumCanBorrow), 0) AS avail, "
                "COALESCE(SUM(NumStorage - NumCanBorrow), 0) AS on_loan FROM book"
            )[0]
            return int(row["avail"] or 0), int(row["on_loan"] or 0)
        except (DatabaseError, IndexError):
            return 0, 0

    def generate_charts(self):
        """Create the statistical charts. Returns the list of PNG paths created."""
        chart_generator.remove_old_charts(CHART_RETENTION_DAYS)
        paths = []
        frequency = [r for r in self.get_circulation_frequency() if r["frequency"] > 0][:10]
        if frequency:
            path = chart_generator.generate_bar_chart(
                [r["book_name"] for r in frequency],
                [r["frequency"] for r in frequency],
                "Top Books by Circulation Frequency",
                "circulation_frequency_bar.png",
            )
            if path:
                paths.append(path)
        available, on_loan = self.get_availability_breakdown()
        if available + on_loan > 0:
            path = chart_generator.generate_pie_chart(
                ["Available", "On loan"],
                [available, on_loan],
                "Copy Availability",
                "availability_pie.png",
            )
            if path:
                paths.append(path)
        return paths


stats_service = StatsService()
