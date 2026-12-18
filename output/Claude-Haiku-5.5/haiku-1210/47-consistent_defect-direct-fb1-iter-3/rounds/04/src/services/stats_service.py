"""System-wide statistics and chart generation."""

from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatsService:
    """Aggregates library statistics from the database."""

    def overview(self):
        book = db_manager.execute_query(
            "SELECT COUNT(*) AS books, COALESCE(SUM(NumStorage), 0) AS stock, "
            "COALESCE(SUM(NumCanBorrow), 0) AS available FROM book"
        )[0]
        users = db_manager.execute_query("SELECT COUNT(*) AS c FROM user")[0]["c"]
        loans = db_manager.execute_query("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1")[0]["c"]
        waiting = db_manager.execute_query(
            "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 0 AND ReturnTime IS NULL AND BookingState > 0"
        )[0]["c"]
        ready = db_manager.execute_query(
            "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 0 AND ReturnTime IS NULL AND BookingState = 0"
        )[0]["c"]
        return {
            "total_books": book["books"],
            "total_copies": book["stock"],
            "available_copies": book["available"],
            "total_users": users,
            "active_loans": loans,
            "waiting_reservations": waiting,
            "ready_reservations": ready,
        }

    def low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return db_manager.execute_query(
            "SELECT BookRowId, BookName, BookId, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, BookName",
            (threshold,),
        )

    def circulation_frequency(self):
        """Circulation counts per book ID, sorted by frequency (descending)."""
        return db_manager.execute_query(
            "SELECT ub.BookId AS BookId, COALESCE(MIN(b.BookName), ub.BookId) AS BookName, COUNT(*) AS Times "
            "FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL "
            "GROUP BY ub.BookId ORDER BY Times DESC, ub.BookId"
        )

    def generate_charts(self):
        """Generate a bar chart (circulation frequency) and a pie chart (copy status). Returns PNG paths."""
        paths = []
        frequency = self.circulation_frequency()[:10]
        if frequency:
            path = chart_generator.bar_chart(
                [row["BookName"] for row in frequency],
                [row["Times"] for row in frequency],
                "Circulation frequency (top 10 books)",
                "circulation_frequency",
            )
            if path:
                paths.append(path)
        overview = self.overview()
        free = max(0, overview["available_copies"] - overview["ready_reservations"])
        path = chart_generator.pie_chart(
            ["Available", "Held for reservation", "On loan"],
            [free, overview["ready_reservations"], overview["active_loans"]],
            "Copy status",
            "copy_status",
        )
        if path:
            paths.append(path)
        return paths


stats_service = StatsService()
