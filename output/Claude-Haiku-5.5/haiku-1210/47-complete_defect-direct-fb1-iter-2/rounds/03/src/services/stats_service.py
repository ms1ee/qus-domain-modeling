"""System-wide statistics and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from services.book_service import book_service
from utils.chart_generator import chart_generator
from utils.database import db_manager, guarded


class StatsService:
    """Aggregated statistics for administrators."""

    @guarded(lambda: {})
    def get_summary(self):
        def count(sql):
            return db_manager.execute_query(sql)[0]["c"]

        return {
            "total_books": count("SELECT COUNT(*) AS c FROM book"),
            "total_copies": count("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
            "total_users": count("SELECT COUNT(*) AS c FROM user"),
            "active_loans": count("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "active_reservations": count("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
        }

    @guarded(lambda: [])
    def get_low_stock_books(self):
        return book_service.low_stock_books(LOW_STOCK_THRESHOLD)

    @guarded(lambda: [])
    def get_circulation_frequency(self):
        """Books sorted by how many circulation records they have (descending)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.id) AS Frequency FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName"
        )

    @guarded(lambda: [])
    def generate_charts(self):
        """Create a bar chart of circulation frequency and a pie chart of copy availability."""
        charts = []
        frequency = self.get_circulation_frequency()[:10]
        if frequency:
            path = chart_generator.bar_chart(
                [row["BookName"] for row in frequency],
                [row["Frequency"] for row in frequency],
                "Top circulated books",
                "circulation_frequency",
            )
            if path:
                charts.append(path)
        available = db_manager.execute_query(
            "SELECT COALESCE(SUM(NumCanBorrow), 0) AS c FROM book"
        )[0]["c"]
        on_loan = db_manager.execute_query(
            "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"
        )[0]["c"]
        pie = chart_generator.pie_chart(
            {"Available": available, "On loan": on_loan},
            "Copy availability",
            "stock_distribution",
        )
        if pie:
            charts.append(pie)
        return charts


stats_service = StatsService()
