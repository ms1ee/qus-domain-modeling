"""System-wide statistics and chart data."""
from config.settings import APP_SETTINGS
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager
from utils.logger import log_error


def _scalar(sql, params=()):
    rows = db_manager.execute_query(sql, params)
    if not rows:
        return 0
    value = list(rows[0].values())[0]
    return int(value or 0)


class StatsService:
    """Read-only statistics for administrators."""

    def get_overview(self):
        """Totals of books, copies, users, loans and reservations."""
        try:
            return {
                "total_books": _scalar("SELECT COUNT(*) FROM book"),
                "total_copies": _scalar("SELECT COALESCE(SUM(NumStorage), 0) FROM book"),
                "total_users": _scalar("SELECT COUNT(*) FROM user"),
                "active_loans": _scalar("SELECT COUNT(*) FROM user_book WHERE BorrowState = 1"),
                "active_reservations": _scalar(
                    "SELECT COUNT(*) FROM user_book WHERE BorrowState = 0 AND BookingState > 0"
                ),
            }
        except DatabaseError:
            return {"total_books": 0, "total_copies": 0, "total_users": 0,
                    "active_loans": 0, "active_reservations": 0}

    def get_low_stock_books(self, threshold=None):
        """Books whose stock quantity is below the threshold (default 3)."""
        limit = APP_SETTINGS["low_stock_threshold"] if threshold is None else threshold
        try:
            return db_manager.execute_query(
                "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
                "ORDER BY NumStorage, BookName",
                (limit,),
            )
        except DatabaseError:
            return []

    def get_circulation_frequency(self):
        """Number of times each book has been borrowed, sorted from most to least."""
        try:
            return db_manager.execute_query(
                "SELECT b.BookId, b.BookName, COUNT(ub.RecordId) AS Times FROM book b "
                "LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
                "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName"
            )
        except DatabaseError:
            return []

    def get_category_distribution(self):
        try:
            return db_manager.execute_query(
                "SELECT COALESCE(Category, 'Uncategorized') AS Category, COUNT(*) AS Titles "
                "FROM book GROUP BY COALESCE(Category, 'Uncategorized') ORDER BY Titles DESC"
            )
        except DatabaseError:
            return []

    def generate_charts(self):
        """Create the statistical charts and return the list of PNG paths created."""
        paths = []
        try:
            frequency = self.get_circulation_frequency()[:10]
            path = chart_generator.generate_bar_chart(
                "Top 10 Books by Circulation Frequency",
                [row["BookName"] for row in frequency],
                [row["Times"] for row in frequency],
                name="circulation_frequency",
                ylabel="Times borrowed",
            )
            if path:
                paths.append(path)

            categories = self.get_category_distribution()
            path = chart_generator.generate_pie_chart(
                "Book Titles by Category",
                [row["Category"] for row in categories],
                [row["Titles"] for row in categories],
                name="category_distribution",
            )
            if path:
                paths.append(path)

            overview = self.get_overview()
            available = _scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) FROM book")
            path = chart_generator.generate_pie_chart(
                "Copy Availability",
                ["Available on shelf", "On loan"],
                [available, overview["active_loans"]],
                name="copy_availability",
            )
            if path:
                paths.append(path)
        except DatabaseError as exc:
            log_error("generate_charts", str(exc))
        return paths


stats_service = StatsService()
