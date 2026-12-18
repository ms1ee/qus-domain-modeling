"""System-wide statistics and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation


class StatisticsService:
    """Aggregates circulation and inventory data for administrators."""

    def _count(self, sql: str, params=()) -> int:
        rows = db_manager.execute_query(sql, params)
        if not rows or rows[0]["total"] is None:
            return 0
        return int(rows[0]["total"])

    def get_overview(self) -> dict:
        try:
            return {
                "total_books": self._count("SELECT COUNT(*) AS total FROM book"),
                "total_copies": self._count("SELECT COALESCE(SUM(NumStorage), 0) AS total FROM book"),
                "total_users": self._count("SELECT COUNT(*) AS total FROM user"),
                "active_loans": self._count("SELECT COUNT(*) AS total FROM user_book WHERE BorrowState = 1"),
                "reservations": self._count("SELECT COUNT(*) AS total FROM user_book "
                                            "WHERE BorrowState = 0 AND BookingState > 0"),
            }
        except DatabaseError:
            return {}

    def low_stock_books(self, threshold: int = LOW_STOCK_THRESHOLD) -> list[dict]:
        """Books whose stock quantity is below the threshold."""
        try:
            return db_manager.execute_query(
                "SELECT BookName AS title, BookId AS book_id, NumStorage AS stock FROM book "
                "WHERE NumStorage < ? ORDER BY NumStorage, BookName", (threshold,))
        except DatabaseError:
            return []

    def circulation_frequency(self) -> list[dict]:
        """Books sorted by how many times they have been borrowed (most first)."""
        try:
            return db_manager.execute_query(
                "SELECT b.BookId AS book_id, b.BookName AS title, COUNT(u.LoanId) AS times "
                "FROM book b LEFT JOIN user_book u ON u.BookId = b.BookId AND u.BookingState = 0 "
                "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName")
        except DatabaseError:
            return []

    def category_distribution(self) -> dict:
        try:
            rows = db_manager.execute_query(
                "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS category, COUNT(*) AS total "
                "FROM book GROUP BY 1 ORDER BY total DESC")
        except DatabaseError:
            return {}
        return {row["category"]: int(row["total"]) for row in rows}

    def generate_charts(self) -> list[str]:
        """Create the statistical charts (PNG files in data/images). Returns saved paths."""
        paths = []
        frequency = self.circulation_frequency()[:10]
        bar = chart_generator.generate_bar_chart(
            [(row["title"][:18], row["times"]) for row in frequency],
            "Top 10 Books by Circulation", prefix="circulation_bar",
            x_label="Book", y_label="Times borrowed")
        if bar:
            paths.append(bar)

        categories = list(self.category_distribution().items())
        pie = chart_generator.generate_pie_chart(categories, "Book Distribution by Category",
                                                 prefix="category_pie")
        if pie:
            paths.append(pie)

        overview = self.get_overview()
        status_items = [
            ("Borrowed", overview.get("active_loans", 0)),
            ("Reserved", overview.get("reservations", 0)),
        ]
        try:
            available = self._count("SELECT COALESCE(SUM(NumCanBorrow), 0) AS total FROM book")
        except DatabaseError:
            available = 0
        status_items.append(("Available", available))
        status_pie = chart_generator.generate_pie_chart(status_items, "Copy Status Overview",
                                                        prefix="status_pie")
        if status_pie:
            paths.append(status_pie)

        log_operation("statistics_charts", None, f"Generated {len(paths)} chart(s)")
        return paths


statistics_service = StatisticsService()
