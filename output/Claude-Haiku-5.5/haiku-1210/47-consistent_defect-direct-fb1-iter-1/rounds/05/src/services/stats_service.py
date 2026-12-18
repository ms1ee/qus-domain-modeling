"""System-wide statistics and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager


class StatsService:
    """Aggregated statistics for administrators."""

    def _scalar(self, sql, params=()):
        rows = db_manager.execute_query(sql, params)
        if not rows:
            return 0
        return list(rows[0].values())[0] or 0

    def get_summary(self):
        """Overall counts for books, copies, users, loans and reservations."""
        try:
            return {
                "total_books": self._scalar("SELECT COUNT(*) FROM book"),
                "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) FROM book"),
                "available_copies": self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) FROM book"),
                "total_users": self._scalar("SELECT COUNT(*) FROM user"),
                "current_loans": self._scalar("SELECT COUNT(*) FROM user_book WHERE BorrowState = 1"),
                "current_reservations": self._scalar("SELECT COUNT(*) FROM user_book WHERE BookingState > 0"),
            }
        except DatabaseError:
            return {}

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose total stock is below the threshold."""
        try:
            return db_manager.execute_query(
                "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? "
                "ORDER BY NumStorage, BookName",
                (threshold,),
            )
        except DatabaseError:
            return []

    def get_circulation_frequency(self):
        """Books sorted by number of times they have been borrowed (most first)."""
        try:
            return db_manager.execute_query(
                "SELECT b.BookId, b.BookName, COUNT(ub.RecordId) AS Times FROM book b "
                "LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
                "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName"
            )
        except DatabaseError:
            return []

    def generate_charts(self):
        """Create a bar chart (top circulation) and a pie chart (availability). Returns saved paths."""
        paths = []
        frequency = [row for row in self.get_circulation_frequency()[:10] if row["Times"] > 0]
        if frequency:
            path = chart_generator.generate_bar_chart(
                "Top 10 Books by Circulation",
                [str(row["BookName"])[:20] for row in frequency],
                [row["Times"] for row in frequency],
                name="circulation_bar",
            )
            if path:
                paths.append(path)
        summary = self.get_summary()
        available = summary.get("available_copies", 0)
        on_loan = summary.get("total_copies", 0) - available
        pie = chart_generator.generate_pie_chart(
            "Copies: Available vs On Loan",
            ["Available", "On loan"],
            [available, on_loan],
            name="availability_pie",
        )
        if pie:
            paths.append(pie)
        return paths


stats_service = StatsService()
